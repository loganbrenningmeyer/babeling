const fs = require('node:fs');
const path = require('node:path');
const vscode = require('vscode');

const world = 'babelingFontHover';
const binding = 'babelingRequestFonts';

function isLocalPage(url) {
  return /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?(?:\/|$)/i.test(url);
}

async function start(tab, source, log) {
  const connection = await tab.startCDPSession();
  const pending = new Map();
  let nextId = 0;
  let sessionId;
  let isReady = false;

  function send(method, params = {}, target = sessionId) {
    const id = ++nextId;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      connection.sendMessage({ id, method, params, sessionId: target }).catch(error => {
        pending.delete(id);
        reject(error);
      });
    });
  }

  async function showFonts({ executionContextId, payload }) {
    const request = Number(payload);
    if (!Number.isSafeInteger(request)) return;

    let objectId;
    try {
      const { result } = await send('Runtime.evaluate', {
        expression: `${world}.request === ${request} ? ${world}.target : null`,
        contextId: executionContextId,
      });
      objectId = result.objectId;
      if (!objectId) return;

      let { nodeId } = await send('DOM.requestNode', { objectId });
      if (!nodeId) {
        await send('DOM.getDocument', { depth: 0 });
        ({ nodeId } = await send('DOM.requestNode', { objectId }));
      }
      const { fonts } = await send('CSS.getPlatformFontsForNode', { nodeId });
      const families = [...new Set(fonts.sort((a, b) => b.glyphCount - a.glyphCount)
        .map(font => font.familyName))];

      await send('Runtime.evaluate', {
        expression: `${world}.show(${request}, ${JSON.stringify(families)})`,
        contextId: executionContextId,
      });
    } catch (error) {
      // Navigation or a DOM update may remove the target while a font lookup is in flight.
      log.trace(String(error));
    } finally {
      if (objectId) await send('Runtime.releaseObject', { objectId }).catch(() => {});
    }
  }

  async function addHover() {
    const { frameTree: { frame } } = await send('Page.getFrameTree');
    if (!isLocalPage(frame.url)) return;
    const { executionContextId } = await send('Page.createIsolatedWorld', { frameId: frame.id, worldName: world });
    const { exceptionDetails } = await send('Runtime.evaluate', { expression: source, contextId: executionContextId });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
  }

  const messages = connection.onDidReceiveMessage(message => {
    const reply = pending.get(message.id);
    if (reply) {
      pending.delete(message.id);
      if (message.error) reply.reject(new Error(message.error.message));
      else reply.resolve(message.result);
    }

    if (message.sessionId !== sessionId) return;
    if (message.method === 'Runtime.bindingCalled' && message.params.name === binding) {
      void showFonts(message.params);
    }
    if (message.method === 'Page.domContentEventFired' && isReady) {
      void addHover().catch(error => log.trace(String(error)));
    }
  });
  const closed = connection.onDidClose(() => {
    messages.dispose();
    closed.dispose();
    for (const { reject } of pending.values()) reject(new Error('Browser tab disconnected'));
    pending.clear();
  });

  try {
    const { targetInfos } = await send('Target.getTargets');
    const page = targetInfos.find(target => target.type === 'page' && target.url === tab.url)
      ?? targetInfos.find(target => target.type === 'page');
    if (!page) throw new Error('Integrated Browser tab has no page target');

    ({ sessionId } = await send('Target.attachToTarget', { targetId: page.targetId, flatten: true }));
    await send('DOM.enable');
    await send('CSS.enable');
    await send('Runtime.enable');
    await send('Runtime.addBinding', { name: binding, executionContextName: world });
    await send('Page.enable');
    isReady = true;
    await addHover();
    return connection;
  } catch (error) {
    await connection.close();
    throw error;
  }
}

function activate(context) {
  const log = vscode.window.createOutputChannel('Font Hover', { log: true });
  context.subscriptions.push(log);
  if (!vscode.window.browserTabs) {
    log.warn('Launch VS Code with --enable-proposed-api babeling-local.font-hover.');
    return;
  }

  const source = fs.readFileSync(path.join(__dirname, 'hover.js'), 'utf8');
  const tabs = new Map();

  function attach(tab) {
    if (!isLocalPage(tab.url) || tabs.has(tab)) return;
    const connection = start(tab, source, log).catch(error => {
      tabs.delete(tab);
      log.warn(`Could not attach Font Hover: ${error.message}`);
    });
    tabs.set(tab, connection);
  }

  function detach(tab) {
    const connection = tabs.get(tab);
    tabs.delete(tab);
    void connection?.then(session => session?.close()).catch(error => log.trace(String(error)));
  }

  for (const tab of vscode.window.browserTabs) attach(tab);
  context.subscriptions.push(
    vscode.window.onDidOpenBrowserTab(attach),
    vscode.window.onDidChangeBrowserTabState(tab => {
      if (isLocalPage(tab.url)) attach(tab);
      else detach(tab);
    }),
    vscode.window.onDidCloseBrowserTab(detach),
    { dispose: () => { for (const tab of tabs.keys()) detach(tab); } },
  );
}

module.exports = { activate };
