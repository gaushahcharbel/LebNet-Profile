/* Automatic local decryption. URL fragments are not sent in HTTP requests. */
"use strict";
const SNAPSHOT_PATH = "data/boston/";
const ENCRYPTED_AAD = "lebnet-viewer-v1:encrypted-snapshot-v1";
let unlockGeneration = 0;

function base64Bytes(value) {
    return Uint8Array.from(atob(value), ch => ch.charCodeAt(0));
}

async function fetchSnapshotText(name) {
    const response = await fetch(SNAPSHOT_PATH + name, {
        credentials: "omit",
        referrerPolicy: "no-referrer",
        redirect: "error",
        cache: "no-cache"
    });
    if (!response.ok) throw new Error("Protected data is unavailable. Try again after the update finishes.");
    return response.text();
}

async function unlockCommunityFromLink() {
    const generation = ++unlockGeneration;
    const access = new URLSearchParams(location.hash.slice(1)).get("access");
    if (!access) return;
    if (!/^[A-Za-z0-9_-]{43}$/.test(access)) {
        setNotice("This private link is incomplete. Ask the sender for the complete link.", true);
        return;
    }
    try {
        if (!window.isSecureContext || !crypto.subtle || typeof DecompressionStream !== "function") {
            throw new Error("Open the complete private link in an up-to-date Chrome, Edge, Firefox or Safari browser.");
        }
        setNotice("Opening the protected Boston community records…");
        const manifest = JSON.parse(await fetchSnapshotText("manifest.txt"));
        if (manifest.format !== "lebnet-encrypted-v1" ||
            !Array.isArray(manifest.parts) || !manifest.parts.length ||
            manifest.parts.length > 200 ||
            new Set(manifest.parts).size !== manifest.parts.length ||
            manifest.parts.some(name => typeof name !== "string" || !/^part-\d{3}\.txt$/.test(name))) {
            throw new Error("The protected data manifest is invalid.");
        }
        const chunks = await Promise.all(manifest.parts.map(fetchSnapshotText));
        const encoded = chunks.join("");
        if (encoded.length > 10_000_000 || !/^[A-Za-z0-9+/]+={0,2}$/.test(encoded)) {
            throw new Error("The protected data file is invalid.");
        }
        const encrypted = base64Bytes(encoded);
        const keyBytes = base64Bytes(access.replace(/-/g, "+").replace(/_/g, "/") + "=");
        const key = await crypto.subtle.importKey("raw", keyBytes, "AES-GCM", false, ["decrypt"]);
        keyBytes.fill(0);
        const decrypted = await crypto.subtle.decrypt({
            name: "AES-GCM",
            iv: encrypted.subarray(0, 12),
            additionalData: new TextEncoder().encode(ENCRYPTED_AAD),
            tagLength: 128
        }, key, encrypted.subarray(12));
        const stream = new Blob([decrypted]).stream().pipeThrough(new DecompressionStream("gzip"));
        const json = await new Response(stream).text();
        const data = validate(JSON.parse(json));
        if (generation !== unlockGeneration) return;
        datasets.set(data.community, data);
        updateSelect();
        openDataset(data.community);
        setNotice("Boston community unlocked · " + app.completed +
            " saved profiles · Decrypted only in this browser. Keep this link private.");
    } catch (error) {
        if (generation !== unlockGeneration) return;
        setNotice("Could not unlock the saved community. Check that you have the entire private link and refresh.", true);
    }
}

const clearCommunityData = $("clearBtn").onclick;
$("clearBtn").onclick = () => {
    ++unlockGeneration;
    history.replaceState(null, "", location.pathname + location.search);
    clearCommunityData();
};

window.addEventListener("hashchange", unlockCommunityFromLink);
unlockCommunityFromLink();
