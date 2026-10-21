// The running instance receives Chromium-reordered argv from the native host.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../electron/main.cjs'), 'utf8');
const body = source.slice(source.indexOf('function messageFile'), source.indexOf('async function incoming'));
const messageFile = new Function('path', `${body}; return messageFile;`)(path);
const file = 'C:\\Users\\me\\AppData\\Local\\SurenaDownloadManager\\browser\\message-abc.json';

test('single-token form', () => {
  assert.equal(messageFile(['SDM.exe', `--browser-message-file=${file}`]), path.resolve(file));
});
test('switches reordered by Chromium', () => {
  assert.equal(messageFile(['SDM.exe', '--browser-message-file', '--allow-file-access-from-files', file]), path.resolve(file));
});
test('normal launch has no message', () => {
  assert.equal(messageFile(['SDM.exe', '--hidden']), null);
});
