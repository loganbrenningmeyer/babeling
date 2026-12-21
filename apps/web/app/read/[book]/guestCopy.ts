import type { UiLang } from "@/app/i18n/locales";

export const guestCopy = {
  en: {
    prepare: "Sign in to prepare this bilingual page",
    title: "Save your place?",
    leave: "Leave without saving",
    save: "Sign in and save",
  },
  pt: {
    prepare: "Entre para preparar esta página bilíngue",
    title: "Salvar sua posição de leitura?",
    leave: "Sair sem salvar",
    save: "Entrar e salvar",
  },
  ar: {
    prepare: "سجّل الدخول لإعداد هذه الصفحة باللغتين",
    title: "هل تريد حفظ موضع القراءة؟",
    leave: "المغادرة دون حفظ",
    save: "تسجيل الدخول والحفظ",
  },
  de: {
    prepare: "Melde dich an, um diese zweisprachige Seite vorzubereiten",
    title: "Leseposition speichern?",
    leave: "Ohne Speichern verlassen",
    save: "Anmelden und speichern",
  },
  es: {
    prepare: "Inicia sesión para preparar esta página bilingüe",
    title: "¿Guardar tu posición de lectura?",
    leave: "Salir sin guardar",
    save: "Iniciar sesión y guardar",
  },
  fr: {
    prepare: "Connectez-vous pour préparer cette page bilingue",
    title: "Enregistrer votre position de lecture ?",
    leave: "Quitter sans enregistrer",
    save: "Se connecter et enregistrer",
  },
  it: {
    prepare: "Accedi per preparare questa pagina bilingue",
    title: "Salvare la posizione di lettura?",
    leave: "Esci senza salvare",
    save: "Accedi e salva",
  },
} satisfies Record<UiLang, { prepare: string; title: string; leave: string; save: string }>;
