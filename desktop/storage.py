"""Community catalog, shared licensed profile cache, durable per-provider progress."""
import sqlite3,json
from contextlib import contextmanager
from pathlib import Path
from providers import profile_key
from excel_export import workbook
from enrichment import slug,name_matches

PRESETS = dict(zip(
    ["Arizona","Atlanta","Bay Area","Boston","Chicago","Houston","LA/OC","London","Michigan","Mid-Atlantic/DC","Montreal","New York","Pacific Northwest","San Diego","Toronto"],
    [75,67,839,215,116,99,446,180,53,217,300,427,110,448,257]))
PRESETS = {k+" Community":v for k,v in PRESETS.items()}
class Store:
    def __init__(self,base):
        self.base=Path(base);self.base.mkdir(exist_ok=True,parents=True)
        self.db=self.base/"communities.sqlite3"
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS communities(name TEXT PRIMARY KEY COLLATE NOCASE, expected INTEGER, note TEXT, file TEXT, original TEXT, total INTEGER DEFAULT 0, links INTEGER DEFAULT 0, matched INTEGER DEFAULT 0, last_provider TEXT);
            CREATE TABLE IF NOT EXISTS profiles(key TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS progress(community TEXT COLLATE NOCASE, file TEXT, provider TEXT, body TEXT, PRIMARY KEY(community,file,provider));
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS excel_recovery(community TEXT COLLATE NOCASE, file TEXT, body TEXT NOT NULL, PRIMARY KEY(community,file));
            """)
            c.executemany("INSERT OR IGNORE INTO communities(name,expected,note) VALUES(?,?,?)",[(k,v,"Marked done in tracker" if k in ("Arizona Community","Atlanta Community") else "Not started in tracker") for k,v in PRESETS.items()])
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.db,timeout=30);c.row_factory=sqlite3.Row
        try:
            with c:yield c
        finally:c.close()
    def list(self):
        with self.connect() as c:return [dict(x) for x in c.execute("SELECT * FROM communities ORDER BY name")]
    def get(self,name):
        with self.connect() as c:
            row=c.execute("SELECT * FROM communities WHERE name=?",(name,)).fetchone()
            return dict(row) if row else None
    def set_workbook(self,name,file,original,total,links):
        with self.connect() as c:
            c.execute("INSERT OR IGNORE INTO communities(name,note) VALUES(?,?)",(name,"Custom community"))
            c.execute("UPDATE communities SET file=?,original=?,total=?,links=?,matched=0,last_provider=NULL WHERE name=?",(file,original,total,links,name))
    def selected(self):
        with self.connect() as c:
            r=c.execute("SELECT value FROM settings WHERE key='selected'").fetchone()
            return r[0] if r else None
    def select(self,name):
        with self.connect() as c:c.execute("INSERT OR REPLACE INTO settings VALUES('selected',?)",(name,))
    def cache(self):
        with self.connect() as c:return {r["key"]:json.loads(r["body"]) for r in c.execute("SELECT * FROM profiles")}
    def save_profiles(self,profiles):
        with self.connect() as c:
            c.executemany("INSERT OR REPLACE INTO profiles VALUES(?,?)",[(profile_key(p),json.dumps(p,ensure_ascii=False)) for p in profiles])
    def statuses(self,name,file,provider):
        with self.connect() as c:
            r=c.execute("SELECT body FROM progress WHERE community=? AND file=? AND provider=?",(name,file,provider)).fetchone()
            return json.loads(r[0]) if r else {}
    def save_progress(self,name,file,provider,statuses,matched):
        with self.connect() as c:
            if provider:
                c.execute("INSERT OR REPLACE INTO progress VALUES(?,?,?,?)",(name,file,provider,json.dumps(statuses,ensure_ascii=False)))
            c.execute("UPDATE communities SET matched=?,last_provider=COALESCE(?,last_provider) WHERE name=? AND file=?",(matched,provider,name,file))
    def recovered(self,name,file):
        with self.connect() as c:
            r=c.execute("SELECT body FROM excel_recovery WHERE community=? AND file=?",(name,file)).fetchone()
            return json.loads(r[0]) if r else {}
    def save_recovered(self,name,file,profiles):
        with self.connect() as c:
            c.execute("INSERT OR REPLACE INTO excel_recovery VALUES(?,?,?)",(name,file,json.dumps(profiles,ensure_ascii=False)))
    def migrate_v4(self):
        """Recover any V4 caches and last workbook, without deleting original files."""
        with self.connect() as c:
            if c.execute("SELECT value FROM settings WHERE key='migrated_v4'").fetchone():return
        session={}
        try:session=json.loads((self.base/"session.json").read_text(encoding="utf-8"))
        except (OSError,ValueError):pass
        for f in self.base.glob("*.cache.json"):
            try:
                data=json.loads(f.read_text(encoding="utf-8"))
                rows=[p for p in data.values() if isinstance(p,dict) and p.get("provider_id") and p.get("aliases")]
                self.save_profiles(rows)
            except (OSError,ValueError,AttributeError,KeyError):continue
        for path in self.base.glob("*.xlsx"):
            try:
                _,_,_,members=workbook(path)
                cur=path.name==session.get("workbook")
                original=(session.get("filename") or path.name) if cur else path.name
                name=next((n for n in PRESETS if n.casefold() in original.casefold()),"Recovered "+path.stem)
                existing=self.get(name)
                if existing and existing["file"] and existing["file"]!=path.name:name="Recovered "+path.stem
                self.set_workbook(name,path.name,original,len(members),sum(bool(m["slug"]) for m in members))
                sf=path.with_suffix(".statuses.json")
                if sf.exists():
                    self.save_progress(name,path.name,"coresignal",json.loads(sf.read_text(encoding="utf-8")),0)
                if cur:self.select(name)
            except (OSError,ValueError,AttributeError,KeyError):continue
        with self.connect() as c:c.execute("INSERT OR REPLACE INTO settings VALUES('migrated_v4','1')")
