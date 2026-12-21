const vscode = require("vscode");
const fs = require("node:fs");
const path = require("node:path");

exports.activate = context => {
  for (const folder of vscode.workspace.workspaceFolders ?? []) {
    const dir = path.join(folder.uri.fsPath, "services/api/scripts");
    if (!fs.existsSync(path.join(dir, "database_viewer.py"))) continue;
    const watcher = fs.watch(dir, async (_, name) => {
      if (!/^\.db-open-[a-f0-9]{16}$/.test(name)) return;
      const file = path.join(dir, name);
      try {
        const link = fs.readFileSync(file, "utf8");
        if (!/^http:\/\/127\.0\.0\.1:\d{1,5}\/#[-_a-zA-Z0-9]{43}$/.test(link)) return;
        fs.unlinkSync(file);
        await vscode.commands.executeCommand("workbench.action.browser.open", link);
      } catch (error) {
        if (error.code !== "ENOENT") vscode.window.showWarningMessage("Open the private database link manually in the integrated browser.");
      }
    });
    context.subscriptions.push({ dispose: () => watcher.close() });
  }
};
