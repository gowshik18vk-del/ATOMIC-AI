import type { ArtifactItem } from "../types/api";

const SANDBOX_CSP =
  "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none'; form-action 'none';";

/**
 * Assemble a self-contained HTML srcDoc with a strict Content Security Policy
 * so untrusted generated code cannot make external network requests or access parent state.
 */
export function buildSandboxedSrcDoc(artifact: ArtifactItem): string {
  const entry =
    artifact.files.find((f) => f.path === artifact.entry_file) ?? artifact.files[0];
  let html = entry?.content ?? "<!DOCTYPE html><html><body></body></html>";

  // Inline any additional CSS/JS files if the model produced multiple files
  const extraCss = artifact.files
    .filter((f) => f.path !== entry?.path && f.path.endsWith(".css"))
    .map((f) => `<style>${f.content}</style>`)
    .join("\n");
  const extraJs = artifact.files
    .filter((f) => f.path !== entry?.path && f.path.endsWith(".js"))
    .map((f) => `<script>${f.content}</script>`)
    .join("\n");

  const cspTag = `<meta http-equiv="Content-Security-Policy" content="${SANDBOX_CSP}">`;

  if (/<head[^>]*>/i.test(html)) {
    html = html.replace(/<head([^>]*)>/i, `<head$1>\n${cspTag}\n${extraCss}`);
  } else if (/<html[^>]*>/i.test(html)) {
    html = html.replace(/<html([^>]*)>/i, `<html$1>\n<head>${cspTag}\n${extraCss}</head>`);
  } else {
    html = `<!DOCTYPE html><html><head>${cspTag}${extraCss}</head><body>${html}</body></html>`;
  }

  if (extraJs) {
    if (/<\/body>/i.test(html)) {
      html = html.replace(/<\/body>/i, `${extraJs}\n</body>`);
    } else {
      html = `${html}\n${extraJs}`;
    }
  }

  return html;
}

export function getSandboxPermissions(html: string): string {
  const hasForm = /<form[\s>]/i.test(html);
  return hasForm ? "allow-scripts allow-forms" : "allow-scripts";
}
