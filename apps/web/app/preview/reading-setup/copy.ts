import type { UiLang } from "@/app/i18n/locales";

type SetupCopy = {
  title: string;
  intro: string;
  saveError: string;
  readingHint: string;
  reference: string;
  referenceHint: string;
  interfaceHint: string;
  choose: string;
  preferences: string;
  preview: string;
  audioCredits: string;
  previewPointer: string;
  previewTouch: string;
  chooseReference: string;
  continue: string;
  skip: string;
  done: string;
  skipped: string;
  demo: string;
  demoSkipped: string;
  back: string;
};

export const setupCopy = {
  ar: {
    saveError: "تعذر حفظ اختياراتك. اضغط على «متابعة» للمحاولة مجددًا.",
    title: "إعداد القراءة",
    intro: "اختر اللغات التي ستستخدمها في Babeling.",
    readingHint: "اللغة التي تريد القراءة بها.",
    reference: "اللغة المرجعية",
    referenceHint: "اللغة التي تظهر إلى جانب النص لمساعدتك على فهمه.",
    interfaceHint: "لغة القوائم والأزرار والتسميات.",
    choose: "اختر لغة",
    preferences: "يمكنك تغيير هذه الاختيارات في أي وقت من التفضيلات.",
    preview: "معاينة القارئ",
    audioCredits: "مصادر التسجيلات الصوتية",
    previewPointer: "مرّر المؤشر فوق كلمة لرؤية ما يقابلها. انقر على كلمة في نص القراءة لمعرفة معناها.",
    previewTouch: "المس كلمة لرؤية ما يقابلها. المس الكلمة المظللة في نص القراءة مرة أخرى لمعرفة معناها.",
    chooseReference: "اختر لغة مرجعية لمعاينة النص هنا.",
    continue: "متابعة",
    skip: "تخطّ الآن",
    done: "كل شيء جاهز للقراءة",
    skipped: "تم تخطّي الإعداد",
    demo: "في التطبيق، تُحفظ اختياراتك الآن وتُطبّق عند التصفّح.",
    demoSkipped: "في التطبيق، ستنتقل إلى التصفّح ويمكنك اختيار لغاتك لاحقًا.",
    back: "العودة إلى الإعداد",
  },
  en: {
    saveError: "Couldn’t save your choices. Select Continue to try again.",
    title: "Set up your reading",
    intro: "Choose the languages you’ll use in Babeling.",
    readingHint: "The language you want to read in.",
    reference: "Reference language",
    referenceHint: "The language shown alongside your text.",
    interfaceHint: "Menus, buttons, and labels.",
    choose: "Choose a language",
    preferences: "You can change these in Preferences anytime.",
    preview: "Reader preview",
    audioCredits: "Audio credits",
    previewPointer: "Hover over a word to see its match. Click a reading word for its meaning.",
    previewTouch: "Tap a word to see its match. Tap the highlighted reading word again to see its meaning.",
    chooseReference: "Choose a reference language to preview the text here.",
    continue: "Continue",
    skip: "Skip for now",
    done: "Ready to read",
    skipped: "Setup skipped",
    demo: "In the app, these choices would now be saved and applied to Browse.",
    demoSkipped: "In the app, you’d now go to Browse and could set your languages later.",
    back: "Back to setup",
  },
  es: {
    saveError: "No se pudieron guardar tus preferencias. Pulsa Continuar para reintentar.",
    title: "Configura tu lectura",
    intro: "Elige los idiomas que usarás en Babeling.",
    readingHint: "El idioma en el que quieres leer.",
    reference: "Idioma de referencia",
    referenceHint: "El idioma que aparece junto a tu texto.",
    interfaceHint: "Menús, botones y etiquetas.",
    choose: "Elige un idioma",
    preferences: "Puedes cambiar estos ajustes en Preferencias cuando quieras.",
    preview: "Vista previa del lector",
    audioCredits: "Créditos de audio",
    previewPointer: "Pasa el cursor sobre una palabra para ver su equivalente. Haz clic en una palabra del texto de lectura para ver su significado.",
    previewTouch: "Toca una palabra para ver su equivalente. Vuelve a tocar la palabra resaltada en el texto de lectura para ver su significado.",
    chooseReference: "Elige un idioma de referencia para ver aquí el texto.",
    continue: "Continuar",
    skip: "Omitir por ahora",
    done: "Todo listo para leer",
    skipped: "Configuración omitida",
    demo: "En la aplicación, estas opciones se guardarían y se aplicarían al catálogo.",
    demoSkipped: "En la aplicación, irías al catálogo y podrías elegir tus idiomas más adelante.",
    back: "Volver a la configuración",
  },
  fr: {
    saveError: "Impossible d’enregistrer vos choix. Sélectionnez Continuer pour réessayer.",
    title: "Configurez votre lecture",
    intro: "Choisissez les langues à utiliser dans Babeling.",
    readingHint: "La langue dans laquelle vous souhaitez lire.",
    reference: "Langue de référence",
    referenceHint: "La langue affichée à côté de votre texte.",
    interfaceHint: "Menus, boutons et libellés.",
    choose: "Choisir une langue",
    preferences: "Vous pouvez modifier ces choix à tout moment dans les préférences.",
    preview: "Aperçu du lecteur",
    audioCredits: "Crédits audio",
    previewPointer: "Survolez un mot pour voir son équivalent. Cliquez sur un mot du texte de lecture pour voir son sens.",
    previewTouch: "Touchez un mot pour voir son équivalent. Touchez à nouveau le mot surligné dans le texte de lecture pour voir son sens.",
    chooseReference: "Choisissez une langue de référence pour afficher le texte ici.",
    continue: "Continuer",
    skip: "Passer pour le moment",
    done: "Tout est prêt pour lire",
    skipped: "Configuration ignorée",
    demo: "Dans l’application, ces choix seraient enregistrés et appliqués au catalogue.",
    demoSkipped: "Dans l’application, vous accéderiez au catalogue et pourriez choisir vos langues plus tard.",
    back: "Revenir à la configuration",
  },
  de: {
    saveError: "Die Auswahl konnte nicht gespeichert werden. Versuche es mit Weiter erneut.",
    title: "Richte dein Leseerlebnis ein",
    intro: "Wähle die Sprachen, die du in Babeling verwenden möchtest.",
    readingHint: "Die Sprache, in der du lesen möchtest.",
    reference: "Referenzsprache",
    referenceHint: "Die Sprache, die neben deinem Text angezeigt wird.",
    interfaceHint: "Menüs, Schaltflächen und Beschriftungen.",
    choose: "Sprache wählen",
    preferences: "Du kannst diese Auswahl jederzeit in den Einstellungen ändern.",
    preview: "Lesevorschau",
    audioCredits: "Audioquellen",
    previewPointer: "Zeige auf ein Wort, um seine Entsprechung zu sehen. Klicke im Lesetext auf ein Wort, um seine Bedeutung zu sehen.",
    previewTouch: "Tippe auf ein Wort, um seine Entsprechung zu sehen. Tippe erneut auf das markierte Wort im Lesetext, um seine Bedeutung zu sehen.",
    chooseReference: "Wähle eine Referenzsprache, um hier den Text zu sehen.",
    continue: "Weiter",
    skip: "Jetzt überspringen",
    done: "Bereit zum Lesen",
    skipped: "Einrichtung übersprungen",
    demo: "In der App würde deine Auswahl gespeichert und im Katalog übernommen.",
    demoSkipped: "In der App würdest du zum Katalog gelangen und könntest deine Sprachen später wählen.",
    back: "Zurück zur Einrichtung",
  },
  it: {
    saveError: "Impossibile salvare le preferenze. Seleziona Continua per riprovare.",
    title: "Imposta la tua lettura",
    intro: "Scegli le lingue da usare in Babeling.",
    readingHint: "La lingua in cui vuoi leggere.",
    reference: "Lingua di riferimento",
    referenceHint: "La lingua mostrata accanto al tuo testo.",
    interfaceHint: "Menu, pulsanti ed etichette.",
    choose: "Scegli una lingua",
    preferences: "Puoi cambiare queste scelte in qualsiasi momento nelle Preferenze.",
    preview: "Anteprima del lettore",
    audioCredits: "Crediti audio",
    previewPointer: "Passa il cursore su una parola per vederne l’equivalente. Fai clic su una parola del testo di lettura per vederne il significato.",
    previewTouch: "Tocca una parola per vederne l’equivalente. Tocca di nuovo la parola evidenziata nel testo di lettura per vederne il significato.",
    chooseReference: "Scegli una lingua di riferimento per vedere qui il testo.",
    continue: "Continua",
    skip: "Salta per ora",
    done: "Tutto pronto per leggere",
    skipped: "Configurazione saltata",
    demo: "Nell’app, queste scelte verrebbero salvate e applicate al catalogo.",
    demoSkipped: "Nell’app, passeresti al catalogo e potresti scegliere le lingue in seguito.",
    back: "Torna alla configurazione",
  },
} satisfies Record<UiLang, SetupCopy>;
