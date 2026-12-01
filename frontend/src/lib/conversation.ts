/**
 * Conversation ids. A document analysed on « Documents & offres » is remembered server-side under an id: it is kept for
 * the session so that « analyse ce document » in the chat answers on that report. « Nouvelle conversation » forgets it.
 */
const KEY = "afi.docConversation";

export const newConversationId = (): string => crypto.randomUUID?.() ?? `c-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

export const documentConversation = (): string | null => sessionStorage.getItem(KEY);

/** Returns the id to send with an analysis, creating and remembering it if needed (or adopting `id`). */
export function rememberDocumentConversation(id?: string): string {
  const v = id ?? documentConversation() ?? newConversationId();
  sessionStorage.setItem(KEY, v);
  return v;
}

export const forgetDocumentConversation = () => sessionStorage.removeItem(KEY);
