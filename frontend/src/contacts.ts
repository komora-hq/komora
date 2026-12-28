import type { Contacts } from '@/api/schema'

/** Whether others can get in touch with someone. Komora has no chat. */
export const hasContacts = ({ phone, telegram, whatsapp }: Contacts) =>
  !!(phone || telegram || whatsapp)
