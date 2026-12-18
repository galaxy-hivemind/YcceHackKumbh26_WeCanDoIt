// HTML-escape for every server- or file-derived string that goes into innerHTML (SEC-001/004). Canvas text needs no escaping.
export const esc = (s: string): string => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
