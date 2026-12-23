import type { UiLang } from "@/app/i18n/locales";

export const guestCopy = {
  en: {
    prepare: "Sign in to prepare this bilingual page",
    title: "Save your place?",
    leave: "Leave without saving",
    save: "Sign in and save",
    explain: "Sign in to explain in context",
  },
  pt: {
    prepare: "Entre para preparar esta página bilíngue",
    title: "Salvar sua posição de leitura?",
    leave: "Sair sem salvar",
    save: "Entrar e salvar",
    explain: "Entre para explicar no contexto",
  },
  ar: {
    prepare: "سجّل الدخول لإعداد هذه الصفحة باللغتين",
    title: "هل تريد حفظ موضع القراءة؟",
    leave: "المغادرة دون حفظ",
    save: "تسجيل الدخول والحفظ",
    explain: "سجّل الدخول للشرح في السياق",
  },
  de: {
    prepare: "Melde dich an, um diese zweisprachige Seite vorzubereiten",
    title: "Leseposition speichern?",
    leave: "Ohne Speichern verlassen",
    save: "Anmelden und speichern",
    explain: "Anmelden für eine Erklärung im Kontext",
  },
  es: {
    prepare: "Inicia sesión para preparar esta página bilingüe",
    title: "¿Guardar tu posición de lectura?",
    leave: "Salir sin guardar",
    save: "Iniciar sesión y guardar",
    explain: "Inicia sesión para explicar en contexto",
  },
  fr: {
    prepare: "Connectez-vous pour préparer cette page bilingue",
    title: "Enregistrer votre position de lecture ?",
    leave: "Quitter sans enregistrer",
    save: "Se connecter et enregistrer",
    explain: "Se connecter pour expliquer en contexte",
  },
  it: {
    prepare: "Accedi per preparare questa pagina bilingue",
    title: "Salvare la posizione di lettura?",
    leave: "Esci senza salvare",
    save: "Accedi e salva",
    explain: "Accedi per spiegare nel contesto",
  },
} satisfies Record<UiLang, { prepare: string; title: string; leave: string; save: string; explain: string }>;
