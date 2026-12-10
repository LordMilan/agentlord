#!/usr/bin/env node
// Save a Playwright storage state (stdin, JSON) as THIS host's msteams session, exactly as msteams' own login does
// (browser/context.js saveAuthenticatedSession): MSAL v4 cache entries decrypted, then session-store writeSessionState
// (encrypted with this machine's key), token cache cleared. Used by bots/teams_login_page.py on the phone (2026-12-07).
// Prints "imported" or exits 1. Never prints a token.
import os from 'os';
import path from 'path';
const D = path.join(os.homedir(), 'tools/msteams/node_modules/msteams-mcp/dist');
const { decryptStorageState } = await import(path.join(D, 'auth/msal-cache-crypto.js'));
const store = await import(path.join(D, 'auth/session-store.js'));
const ex = await import(path.join(D, 'auth/token-extractor.js'));
let raw = '';
for await (const c of process.stdin) raw += c;
const state = JSON.parse(raw);
decryptStorageState(state);
if (!ex.extractSubstrateToken(state)) { console.error('no Teams token in this browser state (not signed in yet?)'); process.exit(1); }
store.writeSessionState(state);
try { (ex.clearTokenCache || store.clearTokenCache || (() => {}))(); } catch (e) { }
console.log('imported');
