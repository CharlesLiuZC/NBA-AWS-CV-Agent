const fs = require('node:fs/promises');
const path = require('node:path');

async function openPage({ targetId } = {}) {
  const endpoint = process.env.CHROME_DEBUG_URL || 'http://127.0.0.1:9229';
  const response = await fetch(targetId ? `${endpoint}/json/list` : `${endpoint}/json/new?about:blank`, { method: targetId ? 'GET' : 'PUT' });
  if (!response.ok) throw new Error(`Chrome debugger: ${response.status}`);
  const result = await response.json();
  const target = targetId ? result.find(item => item.id === targetId) : result;
  if (!target) throw new Error('Chrome target no longer exists');
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.addEventListener('open', resolve, { once: true }); socket.addEventListener('error', reject, { once: true }); });
  let sequence = 0;
  const pending = new Map();
  const exceptions = [];
  socket.addEventListener('message', ({ data }) => {
    const message = JSON.parse(data);
    if (message.method === 'Runtime.exceptionThrown') exceptions.push(message.params.exceptionDetails);
    const call = pending.get(message.id);
    if (call) {
      clearTimeout(call.timeout); pending.delete(message.id);
      if (message.error) call.reject(new Error(JSON.stringify(message.error)));
      else call.resolve(message.result);
    }
  });
  const command = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++sequence;
    const timeout = setTimeout(() => { pending.delete(id); reject(new Error(`Timeout: ${method}`)); }, 15000);
    pending.set(id, { resolve, reject, timeout });
    socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (expression) => {
    const result = await command('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
    return result.result?.value;
  };
  const waitFor = async (expression, timeout = 12000) => {
    const start = Date.now();
    while (Date.now() - start < timeout) {
      if (await evaluate(expression)) return;
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    throw new Error(`Condition timed out: ${expression}`);
  };
  const viewport = (width, height) => command('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  const screenshot = async (filename) => {
    const result = await command('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    await fs.mkdir(path.dirname(filename), { recursive: true });
    await fs.writeFile(filename, Buffer.from(result.data, 'base64'));
  };
  const close = async () => { socket.close(); if (!targetId) await fetch(`${endpoint}/json/close/${target.id}`); };
  await command('Runtime.enable');
  await command('Page.enable');
  return { command, evaluate, waitFor, viewport, screenshot, close, exceptions };
}
module.exports = { openPage };
