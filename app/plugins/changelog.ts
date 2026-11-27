import { readFileSync } from 'node:fs';
import path from 'node:path';
import type { Plugin } from 'vite';

/** Vite plugin that exposes CHANGELOG.md as `virtual:changelog`. */
export function changelogPlugin(repoRoot: string): Plugin {
  const virtualId = 'virtual:changelog';
  const resolvedId = '\0' + virtualId;
  const changelogPath = path.resolve(repoRoot, 'CHANGELOG.md');

  return {
    name: 'changelog',
    resolveId(id) {
      if (id === virtualId) return resolvedId;
    },
    load(id) {
      if (id === resolvedId) {
        const raw = readFileSync(changelogPath, 'utf-8');
        return `export default ${JSON.stringify(raw)};`;
      }
    },
    // The changelog is hand-maintained, so a save has to show up right away
    // -- the virtual module is otherwise read once and cached for good.
    // The file sits above the Vite root, so it has to be watched explicitly.
    configureServer(server) {
      server.watcher.add(changelogPath);
    },
    handleHotUpdate(ctx) {
      if (ctx.file !== changelogPath) return;
      const mod = ctx.server.moduleGraph.getModuleById(resolvedId);
      if (mod) {
        ctx.server.moduleGraph.invalidateModule(mod);
      }
      ctx.server.ws.send({ type: 'full-reload' });
      return [];
    },
  };
}
