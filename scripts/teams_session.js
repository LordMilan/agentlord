#!/usr/bin/env node
// msteams session hand-off between laptop and phone (2026-12-07, ORDER-2015). Never prints a token.
// The msteams CLI (msteams-mcp) encrypts ~/.teams-mcp-server/session-state.json with a key from
// "<hostname>:<username>", so a plain copy does not decrypt on the other host. Commands:
//   info                    refresh-token expiry + age of the session (JSON, no secrets)
//   export <host> <user>    print the session re-encrypted for that machine (stdout; pipe it over ssh)
//   import                  read an export from stdin, check it decrypts here, write it (mode 600, atomic)
'use strict';
const crypto = require('crypto'), fs = require('fs'), os = require('os'), path = require('path');
const DIR = path.join(os.homedir(), '.teams-mcp-server'), FILE = path.join(DIR, 'session-state.json');
const SALT = 'teams-mcp-credential-salt-v1';
const key = id => crypto.scryptSync(id, SALT, 32);
const here = () => `${os.hostname()}:${os.userInfo().username}`;
function dec(d, id) {
  const c = crypto.createDecipheriv('aes-256-gcm', key(id), Buffer.from(d.iv, 'hex'));
  c.setAuthTag(Buffer.from(d.tag, 'hex'));
  return c.update(d.content, 'hex', 'utf8') + c.final('utf8');
}
function enc(s, id) {
  const iv = crypto.randomBytes(16), c = crypto.createCipheriv('aes-256-gcm', key(id), iv);
  const content = c.update(s, 'utf8', 'hex') + c.final('hex');
  return { iv: iv.toString('hex'), content, tag: c.getAuthTag().toString('hex'), version: 1 };
}
function info() {
  const st = fs.statSync(FILE), s = JSON.parse(dec(JSON.parse(fs.readFileSync(FILE, 'utf8')), here()));
  const rts = [];
  for (const o of s.origins || []) for (const kv of o.localStorage || []) {
    if (!/refreshtoken/i.test(kv.name)) continue;
    let v = {}; try { v = JSON.parse(kv.value); } catch (e) { }
    rts.push({ origin: o.origin, expiresOn: v.expiresOn ? +v.expiresOn : null, lastUpdatedAt: v.lastUpdatedAt ? +v.lastUpdatedAt : null,
               encrypted: !v.secret && !!(v.data || v.nonce) });
  }
  const exp = rts.map(r => r.expiresOn).filter(Boolean);
  console.log(JSON.stringify({ host: os.hostname(), mtime: Math.floor(st.mtimeMs / 1000), refresh_tokens: rts.length,
    rt_expires: exp.length ? Math.max(...exp) : null, rts }));
}
function exp(h, u) { process.stdout.write(JSON.stringify(enc(dec(JSON.parse(fs.readFileSync(FILE, 'utf8')), here()), `${h}:${u}`))); }
function imp() {
  let raw = ''; process.stdin.on('data', c => raw += c).on('end', () => {
    const d = JSON.parse(raw), incoming = JSON.parse(dec(d, here()));  // throws if it was not made for this machine
    // never replace a NEWER session (e.g. the phone signed in itself) with an older one from the laptop
    const rtExp = st => Math.max(0, ...[].concat(...(st.origins || []).map(o => (o.localStorage || [])
      .filter(kv => /refreshtoken/i.test(kv.name)).map(kv => { try { return +JSON.parse(kv.value).expiresOn || 0; } catch (e) { return 0; } }))));
    if (fs.existsSync(FILE)) {
      let cur = null; try { cur = JSON.parse(dec(JSON.parse(fs.readFileSync(FILE, 'utf8')), here())); } catch (e) { }
      if (cur && rtExp(cur) > rtExp(incoming)) { console.log('kept newer'); return; }
    }
    fs.mkdirSync(DIR, { recursive: true, mode: 0o700 });
    const tmp = FILE + '.tmp'; fs.writeFileSync(tmp, JSON.stringify(d, null, 2), { mode: 0o600 }); fs.renameSync(tmp, FILE);
    try { fs.unlinkSync(path.join(DIR, 'token-cache.json')); } catch (e) { }
    console.log('imported'); });
}
const [cmd, a, b] = process.argv.slice(2);
if (cmd === 'info') info(); else if (cmd === 'export') exp(a, b); else if (cmd === 'import') imp();
else { console.error('usage: teams_session.js info | export <host> <user> | import'); process.exit(2); }
