import { browserUiLanguage, type UiLang } from "./locales";

const en = {
  crash: "This page couldn’t load.", missing: "This page is unavailable.",
  catalog: "We couldn’t load the catalog.", book: "We couldn’t load this page of the book.",
  retry: "Try again", browse: "Browse", home: "Home",
  progress: "Your reading position hasn’t synced.", local: "This device can’t save your reading position.",
  settings: "Settings couldn’t sync. Check your connection and try again.",
  logout: "Couldn’t sign out. Try again.", library: "Saved book status is unavailable.",
  pdf: "PDF artwork is unavailable.", large: "This file is too large.", invalid: "Check the file format and contents.",
  uncertain: "Upload unconfirmed. Check your library before trying again.", download: "Couldn’t download this book.",
  cancel: "Cancel", busy: "Too many requests. Try again shortly.",
};
export const recovery: Record<UiLang, typeof en> = {
  en,
  ar: {
    crash: "تعذر تحميل هذه الصفحة.", missing: "هذه الصفحة غير متاحة.",
    catalog: "تعذر تحميل الفهرس.", book: "تعذر تحميل هذه الصفحة من الكتاب.",
    retry: "إعادة المحاولة", browse: "تصفّح", home: "الرئيسية",
    progress: "لم تتم مزامنة موضع القراءة.", local: "تعذر حفظ موضع القراءة على هذا الجهاز.",
    settings: "تعذرت مزامنة الإعدادات. تحقّق من اتصالك وأعد المحاولة.",
    logout: "تعذر تسجيل الخروج. أعد المحاولة.", library: "تعذر التحقق من حفظ الكتاب في المكتبة.",
    pdf: "صور ملف PDF غير متاحة.", large: "حجم الملف كبير جدًا.", invalid: "تحقّق من صيغة الملف ومحتواه.",
    uncertain: "لم نتأكد من اكتمال الرفع. تحقّق من مكتبتك قبل المحاولة مجددًا.", download: "تعذر تنزيل الكتاب.",
    cancel: "إلغاء", busy: "طلبات كثيرة. أعد المحاولة بعد قليل.",
  },
  es: {
    crash: "No se pudo cargar la página.", missing: "Página no disponible.",
    catalog: "No se pudo cargar el catálogo.", book: "No se pudo cargar esta página del libro.",
    retry: "Reintentar", browse: "Explorar", home: "Inicio",
    progress: "Tu posición de lectura no se ha sincronizado.", local: "Este dispositivo no puede guardar tu posición de lectura.",
    settings: "No se pudo sincronizar la configuración. Comprueba tu conexión e inténtalo de nuevo.",
    logout: "No se pudo cerrar la sesión. Inténtalo de nuevo.", library: "No se pudo comprobar qué libros están guardados.",
    pdf: "Imágenes del PDF no disponibles.", large: "El archivo es demasiado grande.", invalid: "Comprueba el formato y el contenido del archivo.",
    uncertain: "Carga sin confirmar. Revisa tu biblioteca antes de volver a intentarlo.", download: "No se pudo descargar el libro.",
    cancel: "Cancelar", busy: "Demasiadas solicitudes. Inténtalo en unos instantes.",
  },
  fr: {
    crash: "Impossible de charger cette page.", missing: "Page indisponible.",
    catalog: "Impossible de charger le catalogue.", book: "Impossible de charger cette page du livre.",
    retry: "Réessayer", browse: "Parcourir", home: "Accueil",
    progress: "Votre position de lecture n’est pas synchronisée.", local: "Cet appareil ne peut pas enregistrer votre position de lecture.",
    settings: "Synchronisation des réglages impossible. Vérifiez votre connexion et réessayez.",
    logout: "Déconnexion impossible. Réessayez.", library: "Impossible de vérifier les livres enregistrés.",
    pdf: "Images du PDF indisponibles.", large: "Ce fichier est trop volumineux.", invalid: "Vérifiez le format et le contenu du fichier.",
    uncertain: "Envoi non confirmé. Vérifiez votre bibliothèque avant de réessayer.", download: "Impossible de télécharger le livre.",
    cancel: "Annuler", busy: "Trop de demandes. Réessayez dans un instant.",
  },
  de: {
    crash: "Diese Seite konnte nicht geladen werden.", missing: "Diese Seite ist nicht verfügbar.",
    catalog: "Der Katalog konnte nicht geladen werden.", book: "Diese Buchseite konnte nicht geladen werden.",
    retry: "Erneut versuchen", browse: "Stöbern", home: "Startseite",
    progress: "Deine Leseposition ist nicht synchronisiert.", local: "Dieses Gerät kann deine Leseposition nicht speichern.",
    settings: "Einstellungen konnten nicht synchronisiert werden. Prüfe deine Verbindung und versuche es erneut.",
    logout: "Abmeldung fehlgeschlagen. Versuche es erneut.", library: "Gespeicherte Bücher konnten nicht geprüft werden.",
    pdf: "PDF-Bilder sind nicht verfügbar.", large: "Diese Datei ist zu groß.", invalid: "Prüfe Dateiformat und Inhalt.",
    uncertain: "Upload unbestätigt. Prüfe vor dem nächsten Versuch deine Bibliothek.", download: "Das Buch konnte nicht heruntergeladen werden.",
    cancel: "Abbrechen", busy: "Zu viele Anfragen. Versuche es gleich noch einmal.",
  },
  it: {
    crash: "Impossibile caricare la pagina.", missing: "Pagina non disponibile.",
    catalog: "Impossibile caricare il catalogo.", book: "Impossibile caricare questa pagina del libro.",
    retry: "Riprova", browse: "Esplora", home: "Home",
    progress: "Posizione di lettura non sincronizzata.", local: "Questo dispositivo non può salvare la posizione di lettura.",
    settings: "Impossibile sincronizzare le impostazioni. Controlla la connessione e riprova.",
    logout: "Impossibile uscire. Riprova.", library: "Impossibile verificare i libri salvati.",
    pdf: "Immagini PDF non disponibili.", large: "File troppo grande.", invalid: "Controlla formato e contenuto del file.",
    uncertain: "Caricamento non confermato. Controlla la biblioteca prima di riprovare.", download: "Impossibile scaricare il libro.",
    cancel: "Annulla", busy: "Troppe richieste. Riprova tra poco.",
  },
};

export function recoveryCopy(language?: string) {
  return recovery[browserUiLanguage(language ?? null)];
}
