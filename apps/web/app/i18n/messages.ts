import { isContentLanguage, type TextLang } from "../../types/languageOrder";
import { LANGUAGES } from "../../types/languages.generated";
import { pt } from "./pt";
import { ar } from "./ar";
import { homeMessages } from "./home";
import { isUiLang, UI_LANGS, type UiLang } from "./locales";

export { isUiLang, UI_LANGS, type UiLang };

// -------------------------
// Base Messages Schema
// -- Fields must be shared by all languages
// -------------------------
export type highlightHeader = {
  prefix: string;
  highlight: string;
  suffix: string;
}

export type MessagesSchema = {
  home: typeof homeMessages.en;
  // -------------------------
  // Languages
  // -------------------------
  langs: Record<TextLang, string>,

  // -------------------------
  // Navigation Bar
  // -------------------------
  nav: {
    home: string;
    lightMode: string;
    darkMode: string;
    browse: string;
    library: string;
    reader: string;
    preferences: string;
    signIn: string;
  },

  // -------------------------
  // Upload Page
  // -------------------------
  browse: {
    heading: string;
    browseCatalog: string;
    introduction: string;
    hiddenSearchMatches: string;
    showAllMatches: string;
    addText: string;
    signInToAdd: string;
    booksLabel: string;
    searchLabel: string;
    searchHint: string;
    allBooks: string;
    allBooksIn: string;
    languageFilters: string;
    noReferenceMatches: string;
    readingLanguage: string;
    pages: string;
    hideLibraryBooks: string;
    searchCatalog: string;
    noSearchResults: string;
    emptyLibraryFilter: string;
    includeLibraryBooks: string;
    inLibrary: string;
    readingEditions: string;
    originalLanguage: string;
    allLanguages: string;
    originalsOnly: string;
    originals: string;
    oneBook: string;
    manyBooks: string;
    groupBy: string;
    noGrouping: string;
    originalLanguageGroup: string;
    byGenre: string;
    byLanguage: string;
    display: string;
    covers: string;
    compactList: string;
    empty: string;
    collapse: string;
    viewAll: string;
    reference: string;
    opening: string;
    signInRequired: string;
    unavailable: string;
    openFailed: string;
    requestFailed: string;
    createFailed: string;
    moreFilters: string;
    formLabel: string;
    clearFilters: string;
    noFilteredBooks: string;
    genres: Readonly<Record<string, string>>;
  };

  upload: {
    hero: string;
    heroInfo: string;
    sourceLang: string;
    targetLang: string;
    swapLanguages: string;
    select: string;
    startReading: string;
    textLanguage: string;
    translateTo: string;
    progress: {
      downloadingBook: string;
      preparingUpload: string;
      uploadingDocument: string;
      preparingPages: string;
      savingText: string;
      openingReader: string;
    };
    tabs: {
      importEbook: string;
      uploadFile: string;
      pasteText: string;
    },
    importEbook: {
      searchBy: string;
      language: string;
      searchGutenberg: string;
      searching: string;
      booksFound: string;
      bookFound: string;
      importedBook: string;
      searchFailed: string;
      downloads: string;
      translatedBy: string;
      showing: string;
      prev: string;
      next: string;
    },
    uploadFile: {
      choose: string;
      dropHint: string;
      change: string;
      remove: string;
      unsupported: string;
    },
    pasteText: {
      expand: string;
      collapse: string;
      pasteOrType: string;
    },
  },

  // -------------------------
  // Reader Page
  // -------------------------
  reader: {
    listen: {
      settings: string;
      speed: string;
      voice: { heading: string; female: string; male: string };
      toggle: string;
      heading: { click: string; tap: string };
      instruction: string;
      error: string;
      unavailable: string;
      busy: string;
    },
    // ---- ( Blur-mode Toggle )
    blurModeToggle: {
      header: highlightHeader;
      word: string;
      sentence: string;
      paragraph: string;
    },
    
    // ---- ( Help Popover )
    helpPopover: {
      header: string;
      helpLabel: string;
      touch: { label: string; swipe: string; alignment: string; highlight: string; controls: string; definition: string; listen: string; blur: string };
      shortcutsLabel: string;
      shortcutsBlur: string;
      // -- Page navigation
      pageNav: {
        header: string;
        prevPage: string;
        nextPage: string;
      },
      // -- Reveal / hide original text
      sourceNav: {
        header: highlightHeader;
        revealSent: string;
        hideSent: string;
        revealPar: string;
        hidePar: string;
      },
      // -- Click original words to toggle visibility
      sourceClick: {
        header: highlightHeader;
        toggleVis: string;
      },
      // -- Click translated words for info
      targetClick: {
        header: highlightHeader;
        defineAndExplain: string;
        close: string;
      },
      // -- Click IPA to hear pronunciation
      ipaClick: {
        header: highlightHeader;
        playPronunciation: string;
      },
    },

    // ---- ( Annotation Card )
    annotationCard: {
      dictionary: string;
      alignedWith: string;
      usedHere: string;
      otherMeaning: string;
      otherMeanings: string;
      fewer: string;
      word: string;
      noEntry: string;
      inSentence: string;
      explain: string;
      explaining: string;
      retryExplain: string;
      explainError: string;
      saveError: string;
      details: string;
      lookingUp: string;
      pronounceWord: string;
      stopPronunciation: string;
      playSentence: string;
      playExample: string;
      stopExample: string;
      examples: string;
      baseForm: string;
      sentence: string;
      paragraph: string;
      saveToGlossary: string;
      removeFromGlossary: string;
      savedToGlossary: string;
      definition: string;
      defUnavailable: string;
    },

    // ---- ( General UI )
    general: {
      maximizeReader: string;
      restoreReader: string;
      expandText: string;
      openPanel: string;
      closePanel: string;
      showStudy: string;
      hideStudy: string;
      loadingPage: string;
      showReference: string;
      hideReference: string;
      page: string;
    },
    toc: {
      contents: string;
      closeContents: string;
      tableOfContents: string;
      readingProgress: string;
      of: string;
      pageSingleAbbrev: string;
      pageRangeAbbrev: string;
      goToPage: string;
      go: string;
      untitledDocument: string;
    },
    footer: {
      retranslatePage: string;
      blur: string;
      blurSettingsLabel: string;
      blurHeading: { click: string; tap: string };
      blurInstruction: string;
      swapSourceTarget: string;
      translating: string;
      aligning: string;
      complete: string;
      alignFailed: string;
      translationFailed: string;
      saveFailed: string;
      retry: string;
      swapSaveError: string;
      practice: string;
      newWords: string;
      noPracticeItems: string;
      practiceComplete: string;
      practiceMoreWords: string;
    },
  },

  // -------------------------
  // Preferences Page
  // -------------------------
  preferences: {
    badgePersonalize: string;
    heroInfo: string;
    summarySource: string;
    summaryTarget: string;
    summaryTheme: string;
    languageDefaultsTitle: string;
    languageDefaultsInfo: string;
    preferredSourceLabel: string;
    preferredSourceDescription: string;
    preferredTargetLabel: string;
    preferredTargetDescription: string;
    interfaceLanguageLabel: string;
    interfaceLanguageDescription: string;
    appearanceTitle: string;
    appearanceInfo: string;
    readingSettings: string;
    readerSizeLabel: string;
    readerWidthLabel: string;
    readerWidths: [string, string, string, string, string];
    fontLabel: string;
    pageStyleLabel: string;
    readerThemeAuto: string;
    followAppTheme: string;
    pageStyles: { softWhite: string; paper: string; dark: string };
    serif: string;
    sansSerif: string;
    readerFontLabel: string;
    readerFontDescription: string;
    readerFontError: string;
    quickSwitchTitle: string;
    quickSwitchDescription: string;
    noPreference: string;
    auto: string;
    themeSystem: string;
    themeLight: string;
    themeDark: string;
    themeSystemDescription: string;
    themeLightDescription: string;
    themeDarkDescription: string;
  },

  // -------------------------
  // Library Page
  // -------------------------
  vocabulary: {
    heading: string;
    introduction: string;
    review: {
      start: string;
      originalAnswer: string;
      multipleChoice: string;
      correctChoice: string;
      incorrectChoice: string;
      contextualRecall: string;
      listeningRecall: string;
      listeningPrompt: string;
      checkAnswer: string;
      youTyped: string;
      hearInContext: string;
      fillBlank: string;
      reverseRecall: string;
      blankPrompt: string;
      reversePrompt: string;
      showAnswer: string;
      hint: string;
      blank: string;
      prompt: string;
      expressionPrompt: string;
      progress: string;
      meaning: string;
      show: string;
      again: string;
      gotIt: string;
      requeued: string;
      complete: string;
      reviewedOne: string;
      reviewedMany: string;
      back: string;
    };
    meanings: string;
    meaningCount: string;
    moreMeanings: string;
    contexts: string;
    previousContext: string;
    nextContext: string;
    inContext: string;
    usage: string;
    usageAndExamples: string;
    search: string;
    loading: string;
    mostRecentlySaved: string;
    leastRecentlySaved: string;
    language: string;
    word: string;
    book: string;
    grid: string;
    initial: string;
    previousWord: string;
    nextWord: string;
    undo: string;
    oneWord: string;
    manyWords: string;
    empty: string;
    noMatches: string;
    clearFilters: string;
    loadError: string;
  },
  library: {
    // ---- ( General UI )
    all: string;
    texts: string;
    otherReadings: string;
    savedReadings: string;
    readInAnotherLanguage: string;
    startNewReading: string;
    translations: string;
    glossary: string;
    heading: string;
    introduction: string;
    continueReading: string;
    continue: string;
    continueIn: string;
    loading: string;
    searchLibrary: string;
    personalOnly: string;
    noPersonalTexts: string;
    noSearchResults: string;
    oneDocument: string;
    manyDocuments: string;
    sortBy: string;
    alphabeticalAscending: string;
    alphabeticalDescending: string;
    flipAlphabeticalOrder: string;
    sortGlossary: string;
    mostRecentlyRead: string;
    leastRecentlyRead: string;
    originalLanguage: string;
    recentlyAdded: string;
    loadFailed: string;
    noRecent: string;
    viewLibrary: string;
    recentlyRead: string;
    wordAZ: string;
    languageAZ: string;
    documentTitleAZ: string;
    empty: string;
    openText: string;
    retranslate: string;
    refreshing: string;
    retranslateFailed: string;
    moreOptions: string;
    rename: string;
    author: string;
    title: string;
    documentTitle: string;
    renameFailed: string;
    deleteFromLibrary: string;
    textAndTranslations: string;
    deleteTextDetail: string;
    deleteUploadDetail: string;
    deleteTranslationDetail: (lang: string) => string;
    translationsLoadFailed: string;
    deleteFailed: string;
    cancel: string;
    delete: string;
    addTranslation: string;
    addTranslationFailed: string;
    translateInto: string;
    noTranslationsYet: string;
    progress: string;
    back: string;
    from: string;
    close: string;
    original: string;
    translation: string;
    pageAbbrev: string;
    of: string;
    pages: string;
    documentCover: string;
    error: string;
  }
}

// =========================
// ( English )
// =========================
export const en = {
  home: homeMessages.en,
  // -------------------------
  // Languages
  // -------------------------
  langs: {
    pt: "Portuguese",
    ja: "Japanese",
    ko: "Korean",
    ar: "Arabic",
    en: "English",
    es: "Spanish",
    fr: "French",
    de: "German",
    it: "Italian",
  },

  // -------------------------
  // Navigation Bar
  // -------------------------
  nav: {
    home: "Home",
    lightMode: "Switch to light mode",
    darkMode: "Switch to dark mode",
    browse: "Browse",
    library: "Library",
    reader: "Reader",
    preferences: "Preferences",
    signIn: "Sign In",
  },

  // -------------------------
  // Upload Page
  // -------------------------
  browse: {
    heading: "The catalog",
    browseCatalog: "Browse the catalog",
    introduction: "Pick something a little beyond your comfort zone.",
    hiddenSearchMatches: "Your filters are hiding matching books.",
    showAllMatches: "Show all matches",
    addText: "Add your own text",
    signInToAdd: "Sign in to add text",
    booksLabel: "Catalog books",
    searchLabel: "Search catalog",
    searchHint: "Title, author, or genre",
    allBooks: "All books",
    allBooksIn: "All books in",
    languageFilters: "Language filters",
    noReferenceMatches: "No matching editions pair with {language}.",
    readingLanguage: "Reading language",
    pages: "Pages",
    hideLibraryBooks: "Hide books in my library",
    searchCatalog: "Search catalog...",
    noSearchResults: "No books match your search.",
    emptyLibraryFilter: "No editions outside your library match these filters.",
    includeLibraryBooks: "Include books in my library",
    inLibrary: "In your library",
    readingEditions: "Reading editions",
    originalLanguage: "Original language: {language}",
    allLanguages: "All languages",
    originalsOnly: "Originals only",
    originals: "{language} originals",
    oneBook: "{count} book",
    manyBooks: "{count} books",
    groupBy: "Group by",
    noGrouping: "None",
    originalLanguageGroup: "Original language",
    byGenre: "Genre",
    byLanguage: "By language",
    display: "Display books",
    covers: "Covers",
    compactList: "Compact list",
    empty: "No books match this selection.",
    collapse: "Collapse shelf",
    viewAll: "View all",
    reference: "Reference language",
    opening: "Opening…",
    signInRequired: "Sign in to start reading.",
    unavailable: "The reader is unavailable.",
    openFailed: "Could not open this edition.",
    requestFailed: "Unable to reach the reader. Try again.",
    createFailed: "Could not start reading. Try again.",
    moreFilters: "More",
    formLabel: "Form",
    clearFilters: "Clear filters",
    noFilteredBooks: "No books match these filters.",
    genres: {
      "Novels": "Novels",
      "Collections": "Collections",
      "Novellas": "Novellas",
      "Plays": "Plays",
      "Adventure": "Adventure",
      "Mystery": "Mystery",
      "Horror": "Horror",
      "Comedy": "Comedy",
      "Romance": "Romance",
      "Literary fiction": "Literary fiction",
      "Drama": "Drama",
      "Fairy tales": "Fairy tales",
      "Fantasy": "Fantasy",
      "Gothic": "Gothic",
      "Satire": "Satire",
      "Historical fiction": "Historical fiction",
      "Science fiction": "Science fiction",
      "Short stories": "Short stories",
      "Other": "Other",
    },
  },

  upload: {
    hero: "What would you like to read?",
    heroInfo: "Find a book, upload a file, or enter text to begin.",
    sourceLang: "I speak {language}",
    targetLang: "I want to read in {language}",
    swapLanguages: "Swap languages",
    select: "Select",
    startReading: "Start reading",
    textLanguage: "Text language",
    translateTo: "Translate to",
    progress: {
      downloadingBook: "Downloading book…",
      preparingUpload: "Preparing upload…",
      uploadingDocument: "Uploading document…",
      preparingPages: "Preparing pages…",
      savingText: "Saving text…",
      openingReader: "Opening reader…",
    },
    tabs: {
      importEbook: "Find a book",
      uploadFile: "Upload a file",
      pasteText: "Enter text",
    },
    importEbook: {
      searchBy: "Search by title or author",
      language: "Filter by language",
      searchGutenberg: "Search for a book or author",
      searching: "Searching for books…",
      booksFound: "Books found",
      bookFound: "Book found",
      importedBook: "Imported eBook",
      searchFailed: "Couldn’t search for books. Try again.",
      downloads: "Downloads",
      translatedBy: "Translated by",
      showing: "Showing",
      prev: "Prev",
      next: "Next",
    },
    uploadFile: {
      choose: "Choose file",
      dropHint: "or drop a file here",
      change: "Change",
      remove: "Remove",
      unsupported: "Choose a TXT, EPUB, or PDF file.",
    },
    pasteText: {
      expand: "Expand text editor",
      collapse: "Collapse text editor",
      pasteOrType: "Paste or type your text here...",
    }
  },

  // -------------------------
  // Reader Page
  // -------------------------
  reader: {
    listen: {
      settings: "Listen settings",
      speed: "Playback speed",
      voice: { heading: "Voice", female: "Female", male: "Male" },
      toggle: "Listen",
      heading: { click: "Click to hear", tap: "Tap to hear" },
      instruction: "Select text to hear it",
      error: "Audio unavailable. Select the text to try again.",
      unavailable: "Audio unavailable. Try again.",
      busy: "Pronunciation is busy. Try again in a moment.",
    },
    // ---- ( Blur-mode Toggle )
    blurModeToggle: {
      header: {
        prefix: "Toggle",
        highlight: "original",
        suffix: "text visibility by",
      },
      word: "Word",
      sentence: "Sentence",
      paragraph: "Paragraph",
    },
    
    // ---- ( Help Popover )
    helpPopover: {
      header: "Navigation and Interactions",
      helpLabel: "Help",
      touch: {
        label: "Touch controls",
        swipe: "Swipe left for the next page or right for the previous page.",
        alignment: "Word alignment",
        highlight: "Tap a word to highlight its translation. Tap it again or tap away to clear the highlight.",
        controls: "{language} controls",
        definition: "Hold a reading word to see its definition.",
        listen: "With {icon}Listen on, tap {language} text to hear it.",
        blur: "With {icon}Blur on, tap {language} text to reveal or hide it.",
      },
      shortcutsLabel: "Keyboard shortcuts",
      shortcutsBlur: "Blur controls",
      // -- Page navigation
      pageNav: {
        header: "Page navigation",
        prevPage: "Previous page",
        nextPage: "Next page",
      },
      // -- Reveal / hide original text
      sourceNav: {
        header: {
          prefix: "Reveal / hide",
          highlight: "original",
          suffix: "text",
        },
        revealSent: "Reveal sentence",
        hideSent: "Hide sentence",
        revealPar: "Reveal paragraph",
        hidePar: "Hide paragraph",
      },
      // -- Click original words to toggle visibility
      sourceClick: {
        header: {
          prefix: "Click",
          highlight: "original",
          suffix: "words to toggle visibility"
        },
        toggleVis: "Toggle visibility",
      },
      // -- Click translated words for info
      targetClick: {
        header: {
          prefix: "Click",
          highlight: "translated",
          suffix: "words for info",
        },
        defineAndExplain: "Definition and explanation",
        close: "Close",
      },
      // -- Click IPA to hear pronunciation
      ipaClick: {
        header: {
          prefix: "Click",
          highlight: "IPA",
          suffix: "to hear pronunciation",
        },
        playPronunciation: "Play pronunciation",
      },
    },

    // ---- ( Annotation Card )
    annotationCard: {
      dictionary: "Dictionary",
      alignedWith: "Aligned with",
      usedHere: "Used here",
      otherMeaning: "Show {n} other meaning",
      otherMeanings: "Show {n} other meanings",
      fewer: "Show fewer meanings",
      word: "Word",
      noEntry: "No dictionary match for this form.",
      inSentence: "In this sentence",
      explain: "Explain in context",
      explaining: "Reading this sentence…",
      retryExplain: "Try explanation again",
      explainError: "Couldn’t load the explanation.",
      saveError: "Couldn’t update vocabulary.",
      details: "Details",
      lookingUp: "Looking up definition",
      pronounceWord: "Pronounce word",
      stopPronunciation: "Stop pronunciation",
      playSentence: "Play sentence",
      playExample: "Play example",
      stopExample: "Stop example",
      examples: "Examples",
      baseForm: "From",
      sentence: "Sentence",
      paragraph: "Paragraph",
      saveToGlossary: "Save to vocabulary",
      removeFromGlossary: "Remove from vocabulary",
      savedToGlossary: "Saved “{word}” to vocabulary",
      definition: "Definition",
      defUnavailable: "Definition unavailable",
    },

    // ---- ( General UI )
    general: {
      maximizeReader: "Maximize reader",
      restoreReader: "Restore reader size",
      expandText: "Expand text",
      openPanel: "Open panel",
      closePanel: "Close panel",
      showStudy: "Show study text",
      hideStudy: "Hide study text",
      loadingPage: "Loading page…",
      showReference: "Show reference text",
      hideReference: "Hide reference text",
      page: "Page",
    },
    toc: {
      contents: "Contents",
      closeContents: "Close contents",
      tableOfContents: "Table of Contents",
      readingProgress: "Reading progress",
      of: "of",
      pageSingleAbbrev: "p.",
      pageRangeAbbrev: "pp.",
      goToPage: "Go to page",
      go: "Go",
      untitledDocument: "Untitled document",
    },
    footer: {
      retranslatePage: "Retranslate this page",
      blur: "Blur",
      blurSettingsLabel: "Blur settings",
      blurHeading: { click: "Click to toggle blur", tap: "Tap to toggle blur" },
      blurInstruction: "Select text to reveal or hide it",
      swapSourceTarget: "Reverse practice direction for this book",
      translating: "Translating…",
      aligning: "Aligning words…",
      complete: "Alignment complete",
      alignFailed: "Word highlights could not load.",
      translationFailed: "Could not load the translation.",
      saveFailed: "Could not save this translation.",
      retry: "Retry",
      swapSaveError: "Could not save the reading direction. Try swapping again.",
      practice: "Learn new words",
      newWords: "new words",
      noPracticeItems: "No practice words on this page yet.",
      practiceComplete: "You have practiced all available words on this page.",
      practiceMoreWords: "Practice more words",
    },
  },

  // -------------------------
  // Preferences Page
  // -------------------------
  preferences: {
    badgePersonalize: "Personalize",
    heroInfo: "Set the default languages and appearance Babeling should use whenever you start a new reading session.",
    summarySource: "Source",
    summaryTarget: "Target",
    summaryTheme: "Theme",
    languageDefaultsTitle: "Language Defaults",
    languageDefaultsInfo: "These selections prefill the app for future uploads, reader sessions, and interface copy.",
    preferredSourceLabel: "Preferred source language",
    preferredSourceDescription: "Choose the language your original text usually starts in.",
    preferredTargetLabel: "Preferred target language",
    preferredTargetDescription: "Set the translation language you want preselected most often.",
    interfaceLanguageLabel: "Interface language",
    interfaceLanguageDescription: "This changes menus, controls, and labels throughout the app.",
    appearanceTitle: "Appearance",
    appearanceInfo: "Keep the interface synced to your device or pin it to a specific theme.",
    readingSettings: "Reading settings",
    readerSizeLabel: "Font size",
    readerWidthLabel: "Page width",
    readerWidths: ["Narrowest", "Narrow", "Standard", "Wide", "Widest"],
    fontLabel: "Font",
    pageStyleLabel: "Page style",
    readerThemeAuto: "Auto",
    followAppTheme: "Follow App Theme",
    pageStyles: { softWhite: "Light", paper: "Paper", dark: "Dark" },
    serif: "Serif",
    sansSerif: "Sans serif",
    readerFontLabel: "Reader font",
    readerFontDescription: "Choose the font for both reading panes.",
    readerFontError: "Couldn’t save the font. Try again.",
    quickSwitchTitle: "Quick light or dark switch",
    quickSwitchDescription: "Use the toggle for fast changes, or pick a fixed mode below.",
    noPreference: "No preference",
    auto: "Auto",
    themeSystem: "System",
    themeLight: "Light",
    themeDark: "Dark",
    themeSystemDescription: "Follow your computer or phone preference automatically.",
    themeLightDescription: "Keep the warmer daylight palette on every visit.",
    themeDarkDescription: "Use the darker contrast palette everywhere in the app.",
  },

  // -------------------------
  // Library Page
  // -------------------------
  vocabulary: {
    heading: "Your vocabulary",
    introduction: "All the words you've picked up along the way.",
    review: {
      start: "Review Words",
      originalAnswer: "In the original passage",
      multipleChoice: "Multiple choice",
      correctChoice: "Correct",
      incorrectChoice: "Your answer was incorrect",
      contextualRecall: "Contextual recall",
      listeningRecall: "Listening recall",
      listeningPrompt: "Type what you hear",
      checkAnswer: "Check answer",
      youTyped: "You typed",
      hearInContext: "Hear in context",
      fillBlank: "Fill in the blank",
      reverseRecall: "Reverse recall",
      blankPrompt: "Which word or phrase did the author use?",
      reversePrompt: "What’s the dictionary form in {language}?",
      showAnswer: "Show answer",
      hint: "Sentence hint",
      blank: "blank",
      prompt: "What does this word mean here?",
      expressionPrompt: "What does the expression mean here?",
      progress: "Review progress",
      meaning: "Meaning in context",
      show: "Show meaning",
      again: "Review again",
      gotIt: "Got it",
      requeued: "Back in queue",
      complete: "Review complete",
      reviewedOne: "You reviewed {count} entry.",
      reviewedMany: "You reviewed {count} entries.",
      back: "Back to vocabulary",
    },
    meanings: "Meanings",
    meaningCount: "{count} meanings",
    moreMeanings: "+{count} more",
    contexts: "{count} contexts",
    previousContext: "Previous context",
    nextContext: "Next context",
    inContext: "In context",
    usage: "Usage",
    usageAndExamples: "Usage & examples",
    search: "Search vocabulary",
    loading: "Loading saved words",
    mostRecentlySaved: "Most recently saved",
    leastRecentlySaved: "Least recently saved",
    language: "Language",
    word: "Word",
    book: "Book",
    grid: "Grid",
    initial: "Browse by first letter",
    previousWord: "Previous word",
    nextWord: "Next word",
    undo: "Undo removal",
    oneWord: "{count} saved word",
    manyWords: "{count} saved words",
    empty: "Star a word in the reader to save it here.",
    noMatches: "No saved words match these filters.",
    clearFilters: "Clear filters",
    loadError: "Couldn’t load your vocabulary.",
  },
  library: {
    // ---- ( General UI )
    all: "All",
    texts: "Texts",
    otherReadings: "Other saved readings",
    savedReadings: "Saved readings",
    readInAnotherLanguage: "Read in another language",
    startNewReading: "Start a new reading",
    translations: "Translations",
    glossary: "Vocabulary",
    heading: "Your library",
    introduction: "Everything you're reading, all in one place.",
    continueReading: "Continue reading",
    continue: "Continue",
    continueIn: "Continue in",
    loading: "Loading",
    searchLibrary: "Search library...",
    personalOnly: "My texts only",
    noPersonalTexts: "No personal texts in your library yet.",
    sortBy: "Sort by",
    alphabeticalAscending: "A to Z",
    alphabeticalDescending: "Z to A",
    flipAlphabeticalOrder: "Flip to {direction}",
    sortGlossary: "Sort vocabulary",
    mostRecentlyRead: "Most recently read",
    leastRecentlyRead: "Least recently read",
    originalLanguage: "Original language",
    recentlyAdded: "Recently added",
    loadFailed: "Couldn’t load your library. Try again.",
    noRecent: "No recent documents yet.",
    viewLibrary: "View library",
    recentlyRead: "Recently read",
    wordAZ: "Word (A-Z)",
    languageAZ: "Language (A-Z)",
    documentTitleAZ: "Document title (A-Z)",
    empty: "Start a book from the catalog or add your own text. You can pick up where you left off here.",
    noSearchResults: "No documents match your search.",
    oneDocument: "{count} document",
    manyDocuments: "{count} documents",
    openText: "Open text",
    retranslate: "Retranslate",
    refreshing: "Refreshing your translation…",
    retranslateFailed: "Could not start retranslation.",
    moreOptions: "More options",
    rename: "Rename",
    author: "Author",
    title: "Title",
    documentTitle: "Document title",
    renameFailed: "Could not rename this document.",
    deleteFromLibrary: "Delete from library",
    textAndTranslations: "Text and all translations",
    deleteTextDetail: "This removes the text, all its translations, and their reading progress from your library.",
    deleteUploadDetail: "Deleting this text permanently removes your translations, reading progress, and vocabulary saved from it.",
    deleteTranslationDetail: (lang: string) => `This removes the translation in ${lang} and its reading progress from your library.`,
    translationsLoadFailed: "Couldn’t load the translations.",
    deleteFailed: "Couldn’t delete this item. Try again.",
    cancel: "Cancel",
    delete: "Delete",
    addTranslation: "Add translation",
    addTranslationFailed: "Couldn’t add the translation. Try again.",
    translateInto: "Translate into…",
    noTranslationsYet: "No translations yet",
    progress: "Progress",
    back: "Back",
    from: "from",
    close: "Close",
    original: "Original",
    translation: "Translation",
    pageAbbrev: "p.",
    of: "of",
    pages: "pages",
    documentCover: "Document cover",
    error: "Error",
  }
} satisfies MessagesSchema;

// =========================
// ( Spanish )
// =========================
export const es = {
  home: homeMessages.es,
  // -------------------------
  // Languages
  // -------------------------
  langs: {
    pt: "Portugués",
    ja: "Japonés",
    ko: "Coreano",
    ar: "Árabe",
    en: "Inglés",
    es: "Español",
    fr: "Francés",
    de: "Alemán",
    it: "Italiano",
  },

  // -------------------------
  // Navigation Bar
  // -------------------------
  nav: {
    home: "Inicio",
    lightMode: "Cambiar al modo claro",
    darkMode: "Cambiar al modo oscuro",
    browse: "Explorar",
    library: "Biblioteca",
    reader: "Lector",
    preferences: "Preferencias",
    signIn: "Iniciar sesión",
  },

  // -------------------------
  // Upload Page
  // -------------------------
  browse: {
    heading: "El catálogo",
    browseCatalog: "Explorar el catálogo",
    introduction: "Elige algo que te saque un poco de tu zona de confort.",
    hiddenSearchMatches: "Tus filtros ocultan libros que coinciden con tu búsqueda.",
    showAllMatches: "Ver todas las coincidencias",
    addText: "Añade tu propio texto",
    signInToAdd: "Inicia sesión para añadir texto",
    booksLabel: "Libros del catálogo",
    searchLabel: "Buscar en el catálogo",
    searchHint: "Título, autor o género",
    allBooks: "Todos los libros",
    allBooksIn: "Todos los libros en",
    languageFilters: "Filtros de idioma",
    noReferenceMatches: "Ninguna de estas ediciones tiene una referencia en {language}.",
    readingLanguage: "Idioma de lectura",
    pages: "Páginas",
    hideLibraryBooks: "Ocultar libros de mi biblioteca",
    searchCatalog: "Buscar en el catálogo...",
    noSearchResults: "Ningún libro coincide con tu búsqueda.",
    emptyLibraryFilter: "Ninguna edición fuera de tu biblioteca coincide con estos filtros.",
    includeLibraryBooks: "Incluir libros de mi biblioteca",
    inLibrary: "En tu biblioteca",
    readingEditions: "Ediciones disponibles",
    originalLanguage: "Idioma original: {language}",
    allLanguages: "Todos los idiomas",
    originalsOnly: "Solo originales",
    originals: "Originales en {language}",
    oneBook: "{count} libro",
    manyBooks: "{count} libros",
    groupBy: "Agrupar por",
    noGrouping: "Sin agrupar",
    originalLanguageGroup: "Idioma original",
    byGenre: "Género",
    byLanguage: "Por idioma",
    display: "Vista de libros",
    covers: "Portadas",
    compactList: "Lista compacta",
    empty: "No hay libros que coincidan con esta selección.",
    collapse: "Contraer estante",
    viewAll: "Ver todos",
    reference: "Idioma de referencia",
    opening: "Abriendo…",
    signInRequired: "Inicia sesión para empezar a leer.",
    unavailable: "El lector no está disponible.",
    openFailed: "No se pudo abrir esta edición.",
    requestFailed: "No se pudo conectar con el lector. Inténtalo de nuevo.",
    createFailed: "No se pudo iniciar la lectura. Inténtalo de nuevo.",
    moreFilters: "Más",
    formLabel: "Formato",
    clearFilters: "Borrar filtros",
    noFilteredBooks: "Ningún libro coincide con estos filtros.",
    genres: {
      "Novels": "Novelas",
      "Collections": "Colecciones",
      "Novellas": "Novelas cortas",
      "Plays": "Teatro",
      "Adventure": "Aventura",
      "Mystery": "Misterio",
      "Horror": "Terror",
      "Comedy": "Comedia",
      "Romance": "Romance",
      "Literary fiction": "Ficción literaria",
      "Drama": "Drama",
      "Fairy tales": "Cuentos de hadas",
      "Fantasy": "Fantasía",
      "Gothic": "Literatura gótica",
      "Satire": "Sátira",
      "Historical fiction": "Ficción histórica",
      "Science fiction": "Ciencia ficción",
      "Short stories": "Relatos cortos",
      "Other": "Otros",
    },
  },

  upload: {
    hero: "Nueva lectura",
    heroInfo: "Busca un libro, sube un archivo o ingresa texto para comenzar.",
    sourceLang: "Hablo {language}",
    targetLang: "Quiero leer en {language}",
    swapLanguages: "Intercambiar idiomas",
    select: "Seleccionar",
    startReading: "Empezar a leer",
    textLanguage: "Idioma del texto",
    translateTo: "Traducir a",
    progress: {
      downloadingBook: "Descargando el libro…",
      preparingUpload: "Preparando la subida…",
      uploadingDocument: "Subiendo el documento…",
      preparingPages: "Preparando las páginas…",
      savingText: "Guardando el texto…",
      openingReader: "Abriendo el lector…",
    },
    tabs: {
      importEbook: "Buscar un libro",
      uploadFile: "Subir un archivo",
      pasteText: "Ingresar texto",
    },
    importEbook: {
      searchBy: "Buscar por título o autor",
      language: "Idioma",
      searchGutenberg: "Buscar un libro o autor",
      searching: "Buscando libros…",
      booksFound: "Libros encontrados",
      bookFound: "Libro encontrado",
      importedBook: "Libro electrónico importado",
      searchFailed: "No se pudo realizar la búsqueda. Inténtalo de nuevo.",
      downloads: "Descargas",
      translatedBy: "Traducción de",
      showing: "Mostrando",
      prev: "Anterior",
      next: "Siguiente",
    },
    uploadFile: {
      choose: "Elegir archivo",
      dropHint: "o suelta un archivo aquí",
      change: "Cambiar",
      remove: "Quitar",
      unsupported: "Elige un archivo TXT, EPUB o PDF.",
    },
    pasteText: {
      expand: "Ampliar el editor de texto",
      collapse: "Reducir el editor de texto",
      pasteOrType: "Pega o escribe tu texto aquí...",
    },
  },

  // -------------------------
  // Reader Page
  // -------------------------
  reader: {
    listen: {
      settings: "Ajustes de escucha",
      speed: "Velocidad de reproducción",
      voice: { heading: "Voz", female: "Femenina", male: "Masculina" },
      toggle: "Escuchar",
      heading: { click: "Haz clic para escuchar", tap: "Toca para escuchar" },
      instruction: "Selecciona el texto para escucharlo",
      error: "Audio no disponible. Selecciona el texto para volver a intentarlo.",
      unavailable: "Audio no disponible. Inténtalo de nuevo.",
      busy: "El servicio de pronunciación está ocupado. Inténtalo de nuevo en un momento.",
    },
    // ---- ( Blur-mode Toggle )
    blurModeToggle: {
      header: {
        prefix: "Alternar la visibilidad del texto",
        highlight: "original",
        suffix: "por",
      },
      word: "Palabra",
      sentence: "Oración",
      paragraph: "Párrafo",
    },
    
    // ---- ( Help Popover )
    helpPopover: {
      header: "Navegación e Interacciones",
      helpLabel: "Ayuda",
      touch: {
        label: "Gestos de lectura",
        swipe: "Desliza hacia la izquierda para avanzar una página o hacia la derecha para retroceder.",
        alignment: "Alineación de palabras",
        highlight: "Toca una palabra para resaltar su traducción. Tócala de nuevo o toca fuera para quitar el resaltado.",
        controls: "Controles · {language}",
        definition: "Mantén pulsada una palabra para ver su definición.",
        listen: "Con {icon}Escuchar activo, toca el texto para oírlo.",
        blur: "Con {icon}Desenfoque activo, toca el texto para mostrarlo u ocultarlo.",
      },
      shortcutsLabel: "Atajos de teclado",
      shortcutsBlur: "Controles de desenfoque",
      // -- Page navigation
      pageNav: {
        header: "Navegación de páginas",
        prevPage: "Página anterior",
        nextPage: "Página siguiente",
      },
      // -- Reveal / hide original text
      sourceNav: {
        header: {
          prefix: "Mostrar / ocultar texto",
          highlight: "original",
          suffix: "",
        },
        revealSent: "Mostrar oración",
        hideSent: "Ocultar oración",
        revealPar: "Mostrar párrafo",
        hidePar: "Ocultar párrafo",
      },
      // -- Click original words to toggle visibility
      sourceClick: {
        header: {
          prefix: "Haz clic en palabras del",
          highlight: "original",
          suffix: "para alternar la visibilidad",
        },
        toggleVis: "Alternar visibilidad",
      },
      // -- Click translated words for info
      targetClick: {
        header: {
          prefix: "Haz clic en palabras",
          highlight: "traducidas",
          suffix: "para ver información",
        },
        defineAndExplain: "Definición y explicación",
        close: "Cerrar",
      },
      // -- Click IPA to hear pronunciation
      ipaClick: {
        header: {
          prefix: "Haz clic en",
          highlight: "IPA",
          suffix: "para escuchar la pronunciación",
        },
        playPronunciation: "Reproducir pronunciación",
      },
    },

    // ---- ( Annotation Card )
    annotationCard: {
      dictionary: "Diccionario",
      alignedWith: "Alineado con",
      usedHere: "En este contexto",
      otherMeaning: "Mostrar {n} significado más",
      otherMeanings: "Mostrar {n} significados más",
      fewer: "Mostrar menos significados",
      word: "Palabra",
      noEntry: "No se encontró esta forma en el diccionario.",
      inSentence: "En esta oración",
      explain: "Explicar en contexto",
      explaining: "Leyendo la oración…",
      retryExplain: "Volver a intentar",
      explainError: "No se pudo cargar la explicación.",
      saveError: "No se pudo actualizar el vocabulario.",
      details: "Detalles",
      lookingUp: "Buscando la definición",
      pronounceWord: "Pronunciar palabra",
      stopPronunciation: "Detener pronunciación",
      playSentence: "Escuchar oración",
      playExample: "Escuchar ejemplo",
      stopExample: "Detener ejemplo",
      examples: "Ejemplos",
      baseForm: "De",
      sentence: "Oración",
      paragraph: "Párrafo",
      saveToGlossary: "Guardar en el vocabulario",
      removeFromGlossary: "Quitar del vocabulario",
      savedToGlossary: "«{word}» se ha guardado en el vocabulario",
      definition: "Definición",
      defUnavailable: "Definición no disponible",
    },

    // ---- ( General UI )
    general: {
      maximizeReader: "Maximizar el lector",
      restoreReader: "Restaurar el tamaño del lector",
      expandText: "Ampliar texto",
      openPanel: "Abrir panel",
      closePanel: "Cerrar panel",
      showStudy: "Mostrar texto de estudio",
      hideStudy: "Ocultar texto de estudio",
      loadingPage: "Cargando la página…",
      showReference: "Mostrar texto de referencia",
      hideReference: "Ocultar texto de referencia",
      page: "Página",
    },
    toc: {
      contents: "Contenido",
      closeContents: "Cerrar el contenido",
      tableOfContents: "Tabla de contenido",
      readingProgress: "Progreso de lectura",
      of: "de",
      pageSingleAbbrev: "p.",
      pageRangeAbbrev: "pp.",
      goToPage: "Ir a la página",
      go: "Ir",
      untitledDocument: "Documento sin título",
    },
    footer: {
      retranslatePage: "Volver a traducir esta página",
      blur: "Desenfoque",
      blurSettingsLabel: "Ajustes de desenfoque",
      blurHeading: { click: "Clic para alternar el desenfoque", tap: "Toca para alternar el desenfoque" },
      blurInstruction: "Selecciona el texto para mostrarlo u ocultarlo",
      swapSourceTarget: "Invertir el sentido de la práctica en este libro",
      translating: "Traduciendo…",
      aligning: "Alineando palabras…",
      complete: "Alineación completada",
      alignFailed: "No se pudieron cargar los resaltados.",
      translationFailed: "No se pudo cargar la traducción.",
      saveFailed: "No se pudo guardar la traducción.",
      retry: "Reintentar",
      swapSaveError: "No se pudo guardar el sentido de lectura. Inténtalo de nuevo.",
      practice: "Aprender palabras nuevas",
      newWords: "palabras nuevas",
      noPracticeItems: "Todavía no hay palabras para practicar en esta página.",
      practiceComplete: "Ya has practicado todas las palabras disponibles de esta página.",
      practiceMoreWords: "Practicar más palabras",
    },
  },

  // -------------------------
  // Preferences Page
  // -------------------------
  preferences: {
    badgePersonalize: "Personaliza",
    heroInfo: "Configura los idiomas y la apariencia predeterminados que Babeling debe usar cada vez que inicies una nueva sesión de lectura.",
    summarySource: "Origen",
    summaryTarget: "Destino",
    summaryTheme: "Tema",
    languageDefaultsTitle: "Idiomas predeterminados",
    languageDefaultsInfo: "Estas selecciones rellenan la app para futuras cargas, sesiones de lectura y el texto de la interfaz.",
    preferredSourceLabel: "Idioma de origen preferido",
    preferredSourceDescription: "Elige el idioma en el que suele comenzar tu texto original.",
    preferredTargetLabel: "Idioma de destino preferido",
    preferredTargetDescription: "Define el idioma de traducción que quieres tener preseleccionado con más frecuencia.",
    interfaceLanguageLabel: "Idioma de la interfaz",
    interfaceLanguageDescription: "Esto cambia menús, controles y etiquetas en toda la app.",
    appearanceTitle: "Apariencia",
    appearanceInfo: "Mantén la interfaz sincronizada con tu dispositivo o fíjala en un tema específico.",
    readingSettings: "Ajustes de lectura",
    readerSizeLabel: "Tamaño de fuente",
    readerWidthLabel: "Ancho de página",
    readerWidths: ["Muy estrecho", "Estrecho", "Estándar", "Ancho", "Muy ancho"],
    fontLabel: "Fuente",
    pageStyleLabel: "Estilo de página",
    readerThemeAuto: "Auto",
    followAppTheme: "Seguir el tema de la aplicación",
    pageStyles: { softWhite: "Claro", paper: "Papel", dark: "Oscuro" },
    serif: "Con serifa",
    sansSerif: "Sin serifa",
    readerFontLabel: "Fuente de lectura",
    readerFontDescription: "Elige la fuente para ambos paneles de lectura.",
    readerFontError: "No se pudo guardar la fuente. Inténtalo de nuevo.",
    quickSwitchTitle: "Cambio rápido entre claro y oscuro",
    quickSwitchDescription: "Usa el interruptor para cambios rápidos o elige un modo fijo abajo.",
    noPreference: "Sin preferencia",
    auto: "Automático",
    themeSystem: "Sistema",
    themeLight: "Claro",
    themeDark: "Oscuro",
    themeSystemDescription: "Sigue automáticamente la preferencia de tu computadora o teléfono.",
    themeLightDescription: "Mantén la paleta cálida de luz diurna en cada visita.",
    themeDarkDescription: "Usa la paleta de mayor contraste oscuro en toda la app.",
  },

  // -------------------------
  // Library Page
  // -------------------------
  vocabulary: {
    heading: "Tu vocabulario",
    introduction: "Todas las palabras que has aprendido por el camino.",
    review: {
      start: "Repasar palabras",
      originalAnswer: "En el texto original",
      multipleChoice: "Opción múltiple",
      correctChoice: "Correcto",
      incorrectChoice: "Tu respuesta fue incorrecta",
      contextualRecall: "Recuerdo en contexto",
      listeningRecall: "Recuerdo auditivo",
      listeningPrompt: "Escribe lo que escuchas",
      checkAnswer: "Comprobar respuesta",
      youTyped: "Escribiste",
      hearInContext: "Escuchar en contexto",
      fillBlank: "Completar la frase",
      reverseRecall: "Recuerdo inverso",
      blankPrompt: "¿Qué palabra o expresión usó el autor?",
      reversePrompt: "¿Cuál es la forma de diccionario en {language}?",
      showAnswer: "Mostrar respuesta",
      hint: "Pista en contexto",
      blank: "espacio en blanco",
      prompt: "¿Qué significa esta palabra aquí?",
      expressionPrompt: "¿Qué significa la expresión aquí?",
      progress: "Progreso del repaso",
      meaning: "Significado en contexto",
      show: "Mostrar significado",
      again: "Repasar de nuevo",
      gotIt: "Lo recordé",
      requeued: "Volverá a aparecer",
      complete: "Repaso terminado",
      reviewedOne: "Has repasado {count} entrada.",
      reviewedMany: "Has repasado {count} entradas.",
      back: "Volver al vocabulario",
    },
    meanings: "Significados",
    meaningCount: "{count} significados",
    moreMeanings: "+{count} más",
    contexts: "{count} contextos",
    previousContext: "Contexto anterior",
    nextContext: "Contexto siguiente",
    inContext: "En contexto",
    usage: "Uso",
    usageAndExamples: "Uso y ejemplos",
    search: "Buscar vocabulario",
    loading: "Cargando palabras guardadas",
    mostRecentlySaved: "Guardadas más recientemente",
    leastRecentlySaved: "Guardadas menos recientemente",
    language: "Idioma",
    word: "Palabra",
    book: "Libro",
    grid: "Cuadrícula",
    initial: "Buscar por inicial",
    previousWord: "Palabra anterior",
    nextWord: "Palabra siguiente",
    undo: "Deshacer eliminación",
    oneWord: "{count} palabra guardada",
    manyWords: "{count} palabras guardadas",
    empty: "Marca una palabra con la estrella en el lector para guardarla aquí.",
    noMatches: "Ninguna palabra guardada coincide con estos filtros.",
    clearFilters: "Borrar filtros",
    loadError: "No se pudo cargar tu vocabulario.",
  },
  library: {
    // ---- ( General UI )
    all: "Todo",
    texts: "Textos",
    otherReadings: "Otras lecturas guardadas",
    savedReadings: "Lecturas guardadas",
    readInAnotherLanguage: "Leer en otro idioma",
    startNewReading: "Empezar una nueva lectura",
    translations: "Traducciones",
    glossary: "Vocabulario",
    heading: "Tu biblioteca",
    introduction: "Todo lo que estás leyendo, en un solo lugar.",
    continueReading: "Seguir leyendo",
    continue: "Continuar",
    continueIn: "Continuar en",
    loading: "Cargando",
    searchLibrary: "Buscar en la biblioteca...",
    personalOnly: "Solo mis textos",
    noPersonalTexts: "Todavía no tienes textos propios en tu biblioteca.",
    sortBy: "Ordenar por",
    alphabeticalAscending: "de la A a la Z",
    alphabeticalDescending: "de la Z a la A",
    flipAlphabeticalOrder: "Ordenar {direction}",
    sortGlossary: "Ordenar vocabulario",
    mostRecentlyRead: "Leídos más recientemente",
    leastRecentlyRead: "Leídos menos recientemente",
    originalLanguage: "Idioma original",
    recentlyAdded: "Añadidos recientemente",
    loadFailed: "No se pudo cargar tu biblioteca. Inténtalo de nuevo.",
    noRecent: "Aún no hay documentos recientes.",
    viewLibrary: "Ver biblioteca",
    recentlyRead: "Leídos recientemente",
    wordAZ: "Palabra (A-Z)",
    languageAZ: "Idioma (A-Z)",
    documentTitleAZ: "Título del texto (A-Z)",
    empty: "Empieza un libro del catálogo o añade tu propio texto. Aquí podrás retomar la lectura donde la dejaste.",
    noSearchResults: "Ningún documento coincide con tu búsqueda.",
    oneDocument: "{count} documento",
    manyDocuments: "{count} documentos",
    openText: "Abrir texto",
    retranslate: "Volver a traducir",
    refreshing: "Actualizando tu traducción…",
    retranslateFailed: "No se pudo iniciar la traducción.",
    moreOptions: "Más opciones",
    rename: "Cambiar nombre",
    author: "Autor",
    title: "Título",
    documentTitle: "Título del documento",
    renameFailed: "No se pudo cambiar el título.",
    deleteFromLibrary: "Eliminar de la biblioteca",
    textAndTranslations: "Texto y todas sus traducciones",
    deleteTextDetail: "Se eliminarán de tu biblioteca el texto, todas sus traducciones y su progreso de lectura.",
    deleteUploadDetail: "Al eliminar este texto, se borrarán de forma permanente tus traducciones, tu progreso de lectura y el vocabulario que guardaste de él.",
    deleteTranslationDetail: (lang: string) => `Se eliminarán de tu biblioteca la traducción en ${lang.toLocaleLowerCase()} y su progreso de lectura.`,
    translationsLoadFailed: "No se pudieron cargar las traducciones.",
    deleteFailed: "No se pudo eliminar el elemento. Inténtalo de nuevo.",
    cancel: "Cancelar",
    delete: "Eliminar",
    addTranslation: "Añadir traducción",
    addTranslationFailed: "No se pudo añadir la traducción. Vuelve a intentarlo.",
    translateInto: "Traducir al…",
    noTranslationsYet: "Aún no hay traducciones",
    progress: "Progreso",
    back: "Volver",
    from: "de",
    close: "Cerrar",
    original: "Original",
    translation: "Traducción",
    pageAbbrev: "p.",
    of: "de",
    pages: "páginas",
    documentCover: "Portada del documento",
    error: "Error",
  }
} satisfies MessagesSchema;

// =========================
// ( French )
// =========================
export const fr = {
  home: homeMessages.fr,
  // -------------------------
  // Languages
  // -------------------------
  langs: {
    pt: "Portugais",
    ja: "Japonais",
    ko: "Coréen",
    ar: "Arabe",
    en: "Anglais",
    es: "Espagnol",
    fr: "Français",
    de: "Allemand",
    it: "Italien",
  },

  // -------------------------
  // Navigation Bar
  // -------------------------
  nav: {
    home: "Accueil",
    lightMode: "Passer au mode clair",
    darkMode: "Passer au mode sombre",
    browse: "Parcourir",
    library: "Bibliothèque",
    reader: "Lecture",
    preferences: "Préférences",
    signIn: "Se connecter",
  },

  // -------------------------
  // Upload Page
  // -------------------------
  browse: {
    heading: "Le catalogue",
    browseCatalog: "Parcourir le catalogue",
    introduction: "Choisissez une lecture qui vous fait sortir un peu de votre zone de confort.",
    hiddenSearchMatches: "Vos filtres masquent des livres correspondant à votre recherche.",
    showAllMatches: "Afficher tous les résultats",
    addText: "Ajouter votre propre texte",
    signInToAdd: "Connectez-vous pour ajouter un texte",
    booksLabel: "Livres du catalogue",
    searchLabel: "Rechercher dans le catalogue",
    searchHint: "Titre, auteur ou genre",
    allBooks: "Tous les livres",
    allBooksIn: "Tous les livres en",
    languageFilters: "Filtres de langue",
    noReferenceMatches: "Aucune de ces éditions ne propose de référence en {language}.",
    readingLanguage: "Langue de lecture",
    pages: "Pages",
    hideLibraryBooks: "Masquer les livres de ma bibliothèque",
    searchCatalog: "Rechercher dans le catalogue...",
    noSearchResults: "Aucun livre ne correspond à votre recherche.",
    emptyLibraryFilter: "Aucune édition en dehors de votre bibliothèque ne correspond à ces filtres.",
    includeLibraryBooks: "Inclure les livres de ma bibliothèque",
    inLibrary: "Dans votre bibliothèque",
    readingEditions: "Éditions disponibles",
    originalLanguage: "Langue originale : {language}",
    allLanguages: "Toutes les langues",
    originalsOnly: "Œuvres originales uniquement",
    originals: "Œuvres originales en {language}",
    oneBook: "{count} livre",
    manyBooks: "{count} livres",
    groupBy: "Grouper par",
    noGrouping: "Aucun",
    originalLanguageGroup: "Langue originale",
    byGenre: "Genre",
    byLanguage: "Par langue",
    display: "Affichage des livres",
    covers: "Couvertures",
    compactList: "Liste compacte",
    empty: "Aucun livre ne correspond à cette sélection.",
    collapse: "Réduire la section",
    viewAll: "Tout afficher",
    reference: "Langue de référence",
    opening: "Ouverture…",
    signInRequired: "Connectez-vous pour commencer à lire.",
    unavailable: "La liseuse est indisponible.",
    openFailed: "Impossible d’ouvrir cette édition.",
    requestFailed: "Impossible d’accéder à la liseuse. Réessayez.",
    createFailed: "Impossible de commencer la lecture. Réessayez.",
    moreFilters: "Plus",
    formLabel: "Forme",
    clearFilters: "Effacer les filtres",
    noFilteredBooks: "Aucun livre ne correspond à ces filtres.",
    genres: {
      "Novels": "Romans",
      "Collections": "Recueils",
      "Novellas": "Romans courts",
      "Plays": "Théâtre",
      "Adventure": "Aventure",
      "Mystery": "Mystère",
      "Horror": "Horreur",
      "Comedy": "Comédie",
      "Romance": "Romance",
      "Literary fiction": "Fiction littéraire",
      "Drama": "Drame",
      "Fairy tales": "Contes de fées",
      "Fantasy": "Fantastique",
      "Gothic": "Littérature gothique",
      "Satire": "Satire",
      "Historical fiction": "Fiction historique",
      "Science fiction": "Science-fiction",
      "Short stories": "Nouvelles",
      "Other": "Autres",
    },
  },

  upload: {
    hero: "Nouvelle lecture",
    heroInfo: "Trouvez un livre, téléversez un fichier ou saisissez du texte pour commencer.",
    sourceLang: "Je parle {language}",
    targetLang: "Je veux lire en {language}",
    swapLanguages: "Inverser les langues",
    select: "Sélectionner",
    startReading: "Commencer la lecture",
    textLanguage: "Langue du texte",
    translateTo: "Traduire vers",
    progress: {
      downloadingBook: "Téléchargement du livre…",
      preparingUpload: "Préparation de l’envoi…",
      uploadingDocument: "Envoi du document…",
      preparingPages: "Préparation des pages…",
      savingText: "Enregistrement du texte…",
      openingReader: "Ouverture du lecteur…",
    },
    tabs: {
      importEbook: "Trouver un livre",
      uploadFile: "Téléverser un fichier",
      pasteText: "Saisir du texte",
    },
    importEbook: {
      searchBy: "Rechercher par titre ou par auteur",
      language: "Langue",
      searchGutenberg: "Rechercher un livre ou un auteur",
      searching: "Recherche de livres…",
      booksFound: "Livres trouvés",
      bookFound: "Livre trouvé",
      importedBook: "Livre numérique importé",
      searchFailed: "La recherche a échoué. Réessayez.",
      downloads: "Téléchargements",
      translatedBy: "Traduction de",
      showing: "Affichage",
      prev: "Préc.",
      next: "Suiv.",
    },
    uploadFile: {
      choose: "Choisir un fichier",
      dropHint: "ou déposez un fichier ici",
      change: "Changer",
      remove: "Retirer",
      unsupported: "Choisissez un fichier TXT, EPUB ou PDF.",
    },
    pasteText: {
      expand: "Agrandir la zone de saisie",
      collapse: "Réduire la zone de saisie",
      pasteOrType: "Collez ou saisissez votre texte ici...",
    },
  },

  // -------------------------
  // Reader Page
  // -------------------------
  reader: {
    listen: {
      settings: "Réglages d’écoute",
      speed: "Vitesse de lecture",
      voice: { heading: "Voix", female: "Féminine", male: "Masculine" },
      toggle: "Écouter",
      heading: { click: "Cliquez pour écouter", tap: "Touchez pour écouter" },
      instruction: "Sélectionnez le texte pour l’écouter",
      error: "Audio indisponible. Sélectionnez le texte pour réessayer.",
      unavailable: "Audio indisponible. Réessayez.",
      busy: "Le service de prononciation est occupé. Réessayez dans un instant.",
    },
    // ---- ( Blur-mode Toggle )
    blurModeToggle: {
      header: {
        prefix: "Basculer la visibilité du texte",
        highlight: "original",
        suffix: "par",
      },
      word: "Mot",
      sentence: "Phrase",
      paragraph: "Paragraphe",
    },
    
    // ---- ( Help Popover )
    helpPopover: {
      header: "Navigation et Interactions",
      helpLabel: "Aide",
      touch: {
        label: "Commandes tactiles",
        swipe: "Balayez vers la gauche pour avancer d’une page ou vers la droite pour revenir en arrière.",
        alignment: "Alignement des mots",
        highlight: "Touchez un mot pour surligner sa traduction. Touchez-le à nouveau ou touchez ailleurs pour retirer le surlignage.",
        controls: "Commandes · {language}",
        definition: "Appuyez longuement sur un mot pour voir sa définition.",
        listen: "Avec {icon}Écouter, touchez le texte pour l’entendre.",
        blur: "Avec {icon}Flou, touchez le texte pour le révéler ou le masquer.",
      },
      shortcutsLabel: "Raccourcis clavier",
      shortcutsBlur: "Commandes de flou",
      // -- Page navigation
      pageNav: {
        header: "Navigation des pages",
        prevPage: "Page précédente",
        nextPage: "Page suivante",
      },
      // -- Reveal / hide original text
      sourceNav: {
        header: {
          prefix: "Afficher / masquer le texte",
          highlight: "original",
          suffix: "",
        },
        revealSent: "Afficher la phrase",
        hideSent: "Masquer la phrase",
        revealPar: "Afficher le paragraphe",
        hidePar: "Masquer le paragraphe",
      },
      // -- Click original words to toggle visibility
      sourceClick: {
        header: {
          prefix: "Cliquez sur les mots de l'",
          highlight: "original",
          suffix: "pour basculer la visibilité",
        },
        toggleVis: "Basculer la visibilité",
      },
      // -- Click translated words for info
      targetClick: {
        header: {
          prefix: "Cliquez sur les mots",
          highlight: "traduits",
          suffix: "pour obtenir des informations",
        },
        defineAndExplain: "Définition et explication",
        close: "Fermer",
      },
      // -- Click IPA to hear pronunciation
      ipaClick: {
        header: {
          prefix: "Cliquez sur",
          highlight: "IPA",
          suffix: "pour entendre la prononciation",
        },
        playPronunciation: "Lire la prononciation",
      },
    },

    // ---- ( Annotation Card )
    annotationCard: {
      dictionary: "Dictionnaire",
      alignedWith: "Aligné avec",
      usedHere: "Sens ici",
      otherMeaning: "Afficher {n} autre sens",
      otherMeanings: "Afficher {n} autres sens",
      fewer: "Afficher moins de sens",
      word: "Mot",
      noEntry: "Aucune entrée pour cette forme.",
      inSentence: "Dans cette phrase",
      explain: "Expliquer en contexte",
      explaining: "Lecture de la phrase…",
      retryExplain: "Réessayer",
      explainError: "Impossible de charger l’explication.",
      saveError: "Impossible de mettre à jour le vocabulaire.",
      details: "Détails",
      lookingUp: "Recherche de la définition",
      pronounceWord: "Prononcer le mot",
      stopPronunciation: "Arrêter la prononciation",
      playSentence: "Écouter la phrase",
      playExample: "Écouter l’exemple",
      stopExample: "Arrêter la lecture",
      examples: "Exemples",
      baseForm: "Forme de",
      sentence: "Phrase",
      paragraph: "Paragraphe",
      saveToGlossary: "Ajouter au vocabulaire",
      removeFromGlossary: "Retirer du vocabulaire",
      savedToGlossary: "« {word} » a été enregistré dans le vocabulaire",
      definition: "Définition",
      defUnavailable: "Définition non disponible",
    },

    // ---- ( General UI )
    general: {
      maximizeReader: "Agrandir le lecteur",
      restoreReader: "Rétablir la taille du lecteur",
      expandText: "Agrandir le texte",
      openPanel: "Ouvrir le volet",
      closePanel: "Fermer le volet",
      showStudy: "Afficher le texte étudié",
      hideStudy: "Masquer le texte étudié",
      loadingPage: "Chargement de la page…",
      showReference: "Afficher le texte de référence",
      hideReference: "Masquer le texte de référence",
      page: "Page",
    },
    toc: {
      contents: "Sommaire",
      closeContents: "Fermer le sommaire",
      tableOfContents: "Table des matières",
      readingProgress: "Progression de lecture",
      of: "sur",
      pageSingleAbbrev: "p.",
      pageRangeAbbrev: "pp.",
      goToPage: "Aller à la page",
      go: "Aller",
      untitledDocument: "Document sans titre",
    },
    footer: {
      retranslatePage: "Retraduire cette page",
      blur: "Flou",
      blurSettingsLabel: "Réglages du flou",
      blurHeading: { click: "Flou activé ou désactivé au clic", tap: "Flou activé ou désactivé au toucher" },
      blurInstruction: "Sélectionnez le texte pour le révéler ou le masquer",
      swapSourceTarget: "Inverser le sens de la pratique pour ce livre",
      translating: "Traduction en cours…",
      aligning: "Alignement des mots…",
      complete: "Alignement terminé",
      alignFailed: "Le surlignage des mots a échoué.",
      translationFailed: "Impossible de charger la traduction.",
      saveFailed: "Impossible d’enregistrer la traduction.",
      retry: "Réessayer",
      swapSaveError: "Impossible d’enregistrer le sens de lecture. Réessayez.",
      practice: "Apprendre de nouveaux mots",
      newWords: "nouveaux mots",
      noPracticeItems: "Il n'y a pas encore de mots à pratiquer sur cette page.",
      practiceComplete: "Vous avez pratiqué tous les mots disponibles sur cette page.",
      practiceMoreWords: "Pratiquer d'autres mots",
    },
  },

  // -------------------------
  // Preferences Page
  // -------------------------
  preferences: {
    badgePersonalize: "Personnalisez",
    heroInfo: "Définissez les langues et l'apparence par défaut que Babeling doit utiliser à chaque nouvelle session de lecture.",
    summarySource: "Source",
    summaryTarget: "Cible",
    summaryTheme: "Thème",
    languageDefaultsTitle: "Langues par défaut",
    languageDefaultsInfo: "Ces choix préremplissent l'application pour les futurs imports, sessions de lecture et textes d'interface.",
    preferredSourceLabel: "Langue source préférée",
    preferredSourceDescription: "Choisissez la langue dans laquelle votre texte original commence le plus souvent.",
    preferredTargetLabel: "Langue cible préférée",
    preferredTargetDescription: "Définissez la langue de traduction que vous voulez voir préselectionnée le plus souvent.",
    interfaceLanguageLabel: "Langue de l'interface",
    interfaceLanguageDescription: "Cela modifie les menus, contrôles et libellés dans toute l'application.",
    appearanceTitle: "Apparence",
    appearanceInfo: "Gardez l'interface synchronisée avec votre appareil ou fixez-la sur un thème spécifique.",
    readingSettings: "Réglages de lecture",
    readerSizeLabel: "Taille de police",
    readerWidthLabel: "Largeur de page",
    readerWidths: ["Très étroite", "Étroite", "Standard", "Large", "Très large"],
    fontLabel: "Police",
    pageStyleLabel: "Style de page",
    readerThemeAuto: "Auto",
    followAppTheme: "Suivre le thème de l’application",
    pageStyles: { softWhite: "Clair", paper: "Papier", dark: "Sombre" },
    serif: "Avec empattement",
    sansSerif: "Sans empattement",
    readerFontLabel: "Police de lecture",
    readerFontDescription: "Choisissez la police des deux volets de lecture.",
    readerFontError: "Impossible d’enregistrer la police. Réessayez.",
    quickSwitchTitle: "Bascule rapide clair/sombre",
    quickSwitchDescription: "Utilisez l'interrupteur pour un changement rapide, ou choisissez un mode fixe ci-dessous.",
    noPreference: "Aucune préférence",
    auto: "Auto",
    themeSystem: "Système",
    themeLight: "Clair",
    themeDark: "Sombre",
    themeSystemDescription: "Suivez automatiquement la préférence de votre ordinateur ou téléphone.",
    themeLightDescription: "Conservez la palette plus chaude en mode clair à chaque visite.",
    themeDarkDescription: "Utilisez la palette sombre à contraste renforcé dans toute l'application.",
  },

  // -------------------------
  // Library Page
  // -------------------------
  vocabulary: {
    heading: "Votre vocabulaire",
    introduction: "Tous les mots que vous avez appris en chemin.",
    review: {
      start: "Réviser les mots",
      originalAnswer: "Dans le texte original",
      multipleChoice: "Choix multiple",
      correctChoice: "Bonne réponse",
      incorrectChoice: "Réponse incorrecte",
      contextualRecall: "Rappel en contexte",
      listeningRecall: "Rappel auditif",
      listeningPrompt: "Écrivez ce que vous entendez",
      checkAnswer: "Vérifier",
      youTyped: "Vous avez écrit",
      hearInContext: "Écouter en contexte",
      fillBlank: "Texte à trous",
      reverseRecall: "Rappel inversé",
      blankPrompt: "Quel mot ou quelle expression l’auteur a-t-il utilisé ?",
      reversePrompt: "Quelle est la forme du dictionnaire en {language} ?",
      showAnswer: "Afficher la réponse",
      hint: "Indice en contexte",
      blank: "mot manquant",
      prompt: "Que signifie ce mot ici ?",
      expressionPrompt: "Que signifie l’expression ici ?",
      progress: "Progression de la révision",
      meaning: "Sens en contexte",
      show: "Afficher le sens",
      again: "Revoir",
      gotIt: "J’ai trouvé",
      requeued: "À revoir plus tard",
      complete: "Révision terminée",
      reviewedOne: "Vous avez révisé {count} entrée.",
      reviewedMany: "Vous avez révisé {count} entrées.",
      back: "Retour au vocabulaire",
    },
    meanings: "Sens",
    meaningCount: "{count} sens",
    moreMeanings: "+{count} autres",
    contexts: "{count} contextes",
    previousContext: "Contexte précédent",
    nextContext: "Contexte suivant",
    inContext: "En contexte",
    usage: "Emploi",
    usageAndExamples: "Usage et exemples",
    search: "Rechercher dans le vocabulaire",
    loading: "Chargement des mots enregistrés",
    mostRecentlySaved: "Enregistrés le plus récemment",
    leastRecentlySaved: "Enregistrés le moins récemment",
    language: "Langue",
    word: "Mot",
    book: "Livre",
    grid: "Grille",
    initial: "Parcourir par initiale",
    previousWord: "Mot précédent",
    nextWord: "Mot suivant",
    undo: "Annuler la suppression",
    oneWord: "{count} mot enregistré",
    manyWords: "{count} mots enregistrés",
    empty: "Dans le lecteur, sélectionnez l’étoile d’un mot pour le retrouver ici.",
    noMatches: "Aucun mot enregistré ne correspond à ces filtres.",
    clearFilters: "Effacer les filtres",
    loadError: "Impossible de charger votre vocabulaire.",
  },
  library: {
    // ---- ( General UI )
    all: "Tout",
    texts: "Textes",
    otherReadings: "Autres lectures enregistrées",
    savedReadings: "Lectures enregistrées",
    readInAnotherLanguage: "Lire dans une autre langue",
    startNewReading: "Commencer une nouvelle lecture",
    translations: "Traductions",
    glossary: "Vocabulaire",
    heading: "Votre bibliothèque",
    introduction: "Toutes vos lectures en cours, au même endroit.",
    continueReading: "Continuer la lecture",
    continue: "Continuer",
    continueIn: "Continuer en",
    loading: "Chargement",
    searchLibrary: "Rechercher dans la bibliothèque...",
    personalOnly: "Mes textes uniquement",
    noPersonalTexts: "Votre bibliothèque ne contient pas encore de textes personnels.",
    sortBy: "Trier par",
    alphabeticalAscending: "de A à Z",
    alphabeticalDescending: "de Z à A",
    flipAlphabeticalOrder: "Trier {direction}",
    sortGlossary: "Trier le vocabulaire",
    mostRecentlyRead: "Lus le plus récemment",
    leastRecentlyRead: "Lus le moins récemment",
    originalLanguage: "Langue d'origine",
    recentlyAdded: "Ajoutés récemment",
    loadFailed: "Impossible de charger votre bibliothèque. Réessayez.",
    noRecent: "Aucun document récent.",
    viewLibrary: "Voir la bibliothèque",
    recentlyRead: "Lectures récentes",
    wordAZ: "Mot (A-Z)",
    languageAZ: "Langue (A-Z)",
    documentTitleAZ: "Titre du texte (A-Z)",
    empty: "Commencez un livre du catalogue ou ajoutez votre propre texte. Vous pourrez reprendre votre lecture ici.",
    noSearchResults: "Aucun document ne correspond à votre recherche.",
    oneDocument: "{count} document",
    manyDocuments: "{count} documents",
    openText: "Ouvrir le texte",
    retranslate: "Retraduire",
    refreshing: "Mise à jour de votre traduction…",
    retranslateFailed: "Impossible de lancer la retraduction.",
    moreOptions: "Plus d’options",
    rename: "Renommer",
    author: "Auteur",
    title: "Titre",
    documentTitle: "Titre du document",
    renameFailed: "Impossible de renommer le document.",
    deleteFromLibrary: "Supprimer de la bibliothèque",
    textAndTranslations: "Texte et toutes ses traductions",
    deleteTextDetail: "Le texte, toutes ses traductions et leur progression de lecture seront supprimés de votre bibliothèque.",
    deleteUploadDetail: "Supprimer ce texte effacera définitivement vos traductions, votre progression et le vocabulaire enregistré pour ce texte.",
    deleteTranslationDetail: (lang: string) => `La traduction en ${lang.toLocaleLowerCase()} et sa progression de lecture seront supprimées de votre bibliothèque.`,
    translationsLoadFailed: "Impossible de charger les traductions.",
    deleteFailed: "La suppression a échoué. Veuillez réessayer.",
    cancel: "Annuler",
    delete: "Supprimer",
    addTranslation: "Ajouter une traduction",
    addTranslationFailed: "Impossible d’ajouter la traduction. Réessayez.",
    translateInto: "Traduire en…",
    noTranslationsYet: "Aucune traduction pour le moment",
    progress: "Progression",
    back: "Retour",
    from: "de",
    close: "Fermer",
    original: "Original",
    translation: "Traduction",
    pageAbbrev: "p.",
    of: "sur",
    pages: "pages",
    documentCover: "Couverture du document",
    error: "Erreur",
  }
} satisfies MessagesSchema;

// =========================
// ( German )
// =========================
export const de = {
  home: homeMessages.de,
  // -------------------------
  // Languages
  // -------------------------
  langs: {
    pt: "Portugiesisch",
    ja: "Japanisch",
    ko: "Koreanisch",
    ar: "Arabisch",
    en: "Englisch",
    es: "Spanisch",
    fr: "Französisch",
    de: "Deutsch",
    it: "Italienisch",
  },

  // -------------------------
  // Navigation Bar
  // -------------------------
  nav: {
    home: "Startseite",
    lightMode: "Zum hellen Modus wechseln",
    darkMode: "Zum dunklen Modus wechseln",
    browse: "Stöbern",
    library: "Bibliothek",
    reader: "Lesen",
    preferences: "Einstellungen",
    signIn: "Anmelden",
  },

  // -------------------------
  // Upload Page
  // -------------------------
  browse: {
    heading: "Der Katalog",
    browseCatalog: "Katalog durchsuchen",
    introduction: "Such dir etwas aus, das dich ein wenig aus deiner Komfortzone lockt.",
    hiddenSearchMatches: "Deine Filter blenden passende Bücher aus.",
    showAllMatches: "Alle Treffer anzeigen",
    addText: "Eigenen Text hinzufügen",
    signInToAdd: "Anmelden, um Text hinzuzufügen",
    booksLabel: "Bücher im Katalog",
    searchLabel: "Katalog durchsuchen",
    searchHint: "Titel, Autor oder Genre",
    allBooks: "Alle Bücher",
    allBooksIn: "Alle Bücher auf",
    languageFilters: "Sprachfilter",
    noReferenceMatches: "Keine dieser Ausgaben bietet eine Referenz auf {language}.",
    readingLanguage: "Lesesprache",
    pages: "Seiten",
    hideLibraryBooks: "Bücher in meiner Bibliothek ausblenden",
    searchCatalog: "Katalog durchsuchen...",
    noSearchResults: "Keine Bücher entsprechen deiner Suche.",
    emptyLibraryFilter: "Keine Ausgaben außerhalb deiner Bibliothek entsprechen diesen Filtern.",
    includeLibraryBooks: "Bücher in meiner Bibliothek einbeziehen",
    inLibrary: "In deiner Bibliothek",
    readingEditions: "Verfügbare Ausgaben",
    originalLanguage: "Originalsprache: {language}",
    allLanguages: "Alle Sprachen",
    originalsOnly: "Nur Originale",
    originals: "Originale auf {language}",
    oneBook: "{count} Buch",
    manyBooks: "{count} Bücher",
    groupBy: "Gruppieren nach",
    noGrouping: "Keine Gruppierung",
    originalLanguageGroup: "Originalsprache",
    byGenre: "Genre",
    byLanguage: "Nach Sprache",
    display: "Buchansicht",
    covers: "Cover",
    compactList: "Kompakte Liste",
    empty: "Keine Bücher entsprechen dieser Auswahl.",
    collapse: "Regal einklappen",
    viewAll: "Alle anzeigen",
    reference: "Referenzsprache",
    opening: "Wird geöffnet…",
    signInRequired: "Melde dich an, um mit dem Lesen zu beginnen.",
    unavailable: "Die Leseansicht ist nicht verfügbar.",
    openFailed: "Diese Ausgabe konnte nicht geöffnet werden.",
    requestFailed: "Die Leseansicht ist nicht erreichbar. Versuche es erneut.",
    createFailed: "Der Lesevorgang konnte nicht gestartet werden. Versuche es erneut.",
    moreFilters: "Mehr",
    formLabel: "Form",
    clearFilters: "Filter löschen",
    noFilteredBooks: "Keine Bücher für diese Filter.",
    genres: {
      "Novels": "Romane",
      "Collections": "Sammlungen",
      "Novellas": "Novellen",
      "Plays": "Theaterstücke",
      "Adventure": "Abenteuer",
      "Mystery": "Krimi",
      "Horror": "Horror",
      "Comedy": "Komödie",
      "Romance": "Liebesgeschichten",
      "Literary fiction": "Literarische Fiktion",
      "Drama": "Drama",
      "Fairy tales": "Märchen",
      "Fantasy": "Fantasy",
      "Gothic": "Schauerliteratur",
      "Satire": "Satire",
      "Historical fiction": "Historische Romane",
      "Science fiction": "Science-Fiction",
      "Short stories": "Kurzgeschichten",
      "Other": "Sonstige",
    },
  },

  upload: {
    hero: "Neue Lektüre",
    heroInfo: "Finde ein Buch, lade eine Datei hoch oder gib Text ein, um zu starten.",
    sourceLang: "Ich spreche {language}",
    targetLang: "Ich möchte auf {language} lesen",
    swapLanguages: "Sprachen tauschen",
    select: "Auswählen",
    startReading: "Mit dem Lesen beginnen",
    textLanguage: "Sprache des Textes",
    translateTo: "Übersetzen in",
    progress: {
      downloadingBook: "Buch wird heruntergeladen…",
      preparingUpload: "Upload wird vorbereitet…",
      uploadingDocument: "Dokument wird hochgeladen…",
      preparingPages: "Seiten werden vorbereitet…",
      savingText: "Text wird gespeichert…",
      openingReader: "Leseansicht wird geöffnet…",
    },
    tabs: {
      importEbook: "Ein Buch finden",
      uploadFile: "Datei hochladen",
      pasteText: "Text eingeben",
    },
    importEbook: {
      searchBy: "Nach Titel oder Autor suchen",
      language: "Sprache",
      searchGutenberg: "Nach einem Buch oder Autor suchen",
      searching: "Bücher werden gesucht…",
      booksFound: "Bücher gefunden",
      bookFound: "Buch gefunden",
      importedBook: "Importiertes E-Book",
      searchFailed: "Die Buchsuche ist fehlgeschlagen. Versuche es erneut.",
      downloads: "Downloads",
      translatedBy: "Übersetzt von",
      showing: "Angezeigt",
      prev: "Zurück",
      next: "Weiter",
    },
    uploadFile: {
      choose: "Datei auswählen",
      dropHint: "oder eine Datei hier ablegen",
      change: "Ändern",
      remove: "Entfernen",
      unsupported: "Wähle eine TXT-, EPUB- oder PDF-Datei aus.",
    },
    pasteText: {
      expand: "Textfeld vergrößern",
      collapse: "Textfeld verkleinern",
      pasteOrType: "Füge hier deinen Text ein oder tippe ihn ein...",
    },
  },

  // -------------------------
  // Reader Page
  // -------------------------
  reader: {
    listen: {
      settings: "Höreinstellungen",
      speed: "Wiedergabegeschwindigkeit",
      voice: { heading: "Stimme", female: "Weiblich", male: "Männlich" },
      toggle: "Anhören",
      heading: { click: "Zum Anhören klicken", tap: "Zum Anhören tippen" },
      instruction: "Text auswählen, um ihn anzuhören",
      error: "Audio nicht verfügbar. Wähle den Text erneut aus.",
      unavailable: "Audio nicht verfügbar. Versuche es erneut.",
      busy: "Die Sprachausgabe ist ausgelastet. Versuche es gleich noch einmal.",
    },
    // ---- ( Blur-mode Toggle )
    blurModeToggle: {
      header: {
        prefix: "Sichtbarkeit des",
        highlight: "Originaltexts",
        suffix: "umschalten nach",
      },
      word: "Wort",
      sentence: "Satz",
      paragraph: "Absatz",
    },
    
    // ---- ( Help Popover )
    helpPopover: {
      header: "Navigation und Interaktionen",
      helpLabel: "Hilfe",
      touch: {
        label: "Touch-Gesten",
        swipe: "Wische nach links für die nächste Seite oder nach rechts für die vorherige.",
        alignment: "Wortzuordnung",
        highlight: "Tippe auf ein Wort, um seine Übersetzung zu markieren. Tippe erneut darauf oder daneben, um die Markierung zu entfernen.",
        controls: "Steuerung · {language}",
        definition: "Halte ein Wort gedrückt, um seine Definition zu sehen.",
        listen: "Mit {icon}Vorlesen hörst du den Text durch Antippen.",
        blur: "Mit {icon}Unschärfe blendest du Text durch Antippen ein oder aus.",
      },
      shortcutsLabel: "Tastenkürzel",
      shortcutsBlur: "Unschärfesteuerung",
      // -- Page navigation
      pageNav: {
        header: "Seitennavigation",
        prevPage: "Vorherige Seite",
        nextPage: "Nächste Seite",
      },
      // -- Reveal / hide original text
      sourceNav: {
        header: {
          prefix: "",
          highlight: "Originaltext",
          suffix: "einblenden / ausblenden",
        },
        revealSent: "Satz einblenden",
        hideSent: "Satz ausblenden",
        revealPar: "Absatz einblenden",
        hidePar: "Absatz ausblenden",
      },
      // -- Click original words to toggle visibility
      sourceClick: {
        header: {
          prefix: "Auf Wörter im",
          highlight: "Original",
          suffix: "klicken, um die Sichtbarkeit umzuschalten",
        },
        toggleVis: "Sichtbarkeit umschalten",
      },
      // -- Click translated words for info
      targetClick: {
        header: {
          prefix: "Auf",
          highlight: "übersetzte",
          suffix: "Wörter klicken, um Infos zu sehen",
        },
        defineAndExplain: "Definition und Erklärung",
        close: "Schließen",
      },
      // -- Click IPA to hear pronunciation
      ipaClick: {
        header: {
          prefix: "Auf",
          highlight: "IPA",
          suffix: "klicken, um die Aussprache zu hören",
        },
        playPronunciation: "Aussprache abspielen",
      },
    },

    // ---- ( Annotation Card )
    annotationCard: {
      dictionary: "Wörterbuch",
      alignedWith: "Zugeordnet zu",
      usedHere: "Hier gemeint",
      otherMeaning: "{n} weitere Bedeutung anzeigen",
      otherMeanings: "{n} weitere Bedeutungen anzeigen",
      fewer: "Weniger Bedeutungen anzeigen",
      word: "Wort",
      noEntry: "Kein Eintrag für diese Form.",
      inSentence: "In diesem Satz",
      explain: "Im Kontext erklären",
      explaining: "Satz wird gelesen…",
      retryExplain: "Erneut versuchen",
      explainError: "Die Erklärung konnte nicht geladen werden.",
      saveError: "Der Wortschatz konnte nicht aktualisiert werden.",
      details: "Details",
      lookingUp: "Definition wird gesucht",
      pronounceWord: "Wort anhören",
      stopPronunciation: "Aussprache stoppen",
      playSentence: "Satz anhören",
      playExample: "Beispiel anhören",
      stopExample: "Wiedergabe stoppen",
      examples: "Beispiele",
      baseForm: "Grundform:",
      sentence: "Satz",
      paragraph: "Absatz",
      saveToGlossary: "Im Wortschatz speichern",
      removeFromGlossary: "Aus dem Wortschatz entfernen",
      savedToGlossary: "„{word}“ im Wortschatz gespeichert",
      definition: "Definition",
      defUnavailable: "Definition nicht verfügbar",
    },

    // ---- ( General UI )
    general: {
      maximizeReader: "Leseansicht maximieren",
      restoreReader: "Ursprüngliche Größe wiederherstellen",
      expandText: "Text vergrößern",
      openPanel: "Bereich öffnen",
      closePanel: "Bereich schließen",
      showStudy: "Lerntext anzeigen",
      hideStudy: "Lerntext ausblenden",
      loadingPage: "Seite wird geladen…",
      showReference: "Referenztext anzeigen",
      hideReference: "Referenztext ausblenden",
      page: "Seite",
    },
    toc: {
      contents: "Inhalt",
      closeContents: "Inhaltsverzeichnis schließen",
      tableOfContents: "Inhaltsverzeichnis",
      readingProgress: "Lesefortschritt",
      of: "von",
      pageSingleAbbrev: "S.",
      pageRangeAbbrev: "S.",
      goToPage: "Gehe zu Seite",
      go: "Los",
      untitledDocument: "Unbenanntes Dokument",
    },
    footer: {
      retranslatePage: "Diese Seite neu übersetzen",
      blur: "Unschärfe",
      blurSettingsLabel: "Unschärfeeinstellungen",
      blurHeading: { click: "Unschärfe per Klick umschalten", tap: "Unschärfe per Antippen umschalten" },
      blurInstruction: "Text auswählen, um ihn ein- oder auszublenden",
      swapSourceTarget: "Lernrichtung für dieses Buch wechseln",
      translating: "Übersetzung läuft…",
      aligning: "Wörter werden zugeordnet…",
      complete: "Wortzuordnung abgeschlossen",
      alignFailed: "Die Wortmarkierungen konnten nicht geladen werden.",
      translationFailed: "Die Übersetzung konnte nicht geladen werden.",
      saveFailed: "Die Übersetzung konnte nicht gespeichert werden.",
      retry: "Erneut versuchen",
      swapSaveError: "Die Leserichtung konnte nicht gespeichert werden. Versuche es erneut.",
      practice: "Neue Wörter lernen",
      newWords: "neue Wörter",
      noPracticeItems: "Auf dieser Seite gibt es noch keine Übungswörter.",
      practiceComplete: "Du hast alle verfügbaren Wörter auf dieser Seite geübt.",
      practiceMoreWords: "Weitere Wörter üben",
    },
  },

  // -------------------------
  // Preferences Page
  // -------------------------
  preferences: {
    badgePersonalize: "Personalisieren",
    heroInfo: "Lege die Standardsprachen und das Erscheinungsbild fest, die Babeling bei jeder neuen Lesesitzung verwenden soll.",
    summarySource: "Quelle",
    summaryTarget: "Ziel",
    summaryTheme: "Design",
    languageDefaultsTitle: "Sprachstandards",
    languageDefaultsInfo: "Diese Einstellungen füllen die App bei künftigen Uploads, Lesesitzungen und Oberflächentexten vorab aus.",
    preferredSourceLabel: "Bevorzugte Ausgangssprache",
    preferredSourceDescription: "Wähle die Sprache, in der dein Originaltext normalerweise beginnt.",
    preferredTargetLabel: "Bevorzugte Zielsprache",
    preferredTargetDescription: "Lege die Übersetzungssprache fest, die am häufigsten vorausgewählt sein soll.",
    interfaceLanguageLabel: "Oberflächensprache",
    interfaceLanguageDescription: "Dadurch ändern sich Menüs, Bedienelemente und Beschriftungen in der gesamten App.",
    appearanceTitle: "Erscheinungsbild",
    appearanceInfo: "Halte die Oberfläche mit deinem Gerät synchron oder setze sie auf ein festes Design.",
    readingSettings: "Leseeinstellungen",
    readerSizeLabel: "Schriftgröße",
    readerWidthLabel: "Seitenbreite",
    readerWidths: ["Sehr schmal", "Schmal", "Standard", "Breit", "Sehr breit"],
    fontLabel: "Schriftart",
    pageStyleLabel: "Seitenstil",
    readerThemeAuto: "Auto",
    followAppTheme: "App-Design übernehmen",
    pageStyles: { softWhite: "Hell", paper: "Papier", dark: "Dunkel" },
    serif: "Serifen",
    sansSerif: "Serifenlos",
    readerFontLabel: "Leseschrift",
    readerFontDescription: "Wähle die Schrift für beide Lesebereiche.",
    readerFontError: "Die Schrift konnte nicht gespeichert werden. Versuche es erneut.",
    quickSwitchTitle: "Schneller Hell/Dunkel-Wechsel",
    quickSwitchDescription: "Nutze den Schalter für schnelle Änderungen oder wähle unten einen festen Modus.",
    noPreference: "Keine Präferenz",
    auto: "Automatisch",
    themeSystem: "System",
    themeLight: "Hell",
    themeDark: "Dunkel",
    themeSystemDescription: "Übernimm automatisch die Einstellung deines Computers oder Telefons.",
    themeLightDescription: "Behalte die hellere Tageslicht-Palette bei jedem Besuch.",
    themeDarkDescription: "Verwende die dunklere, kontrastreiche Palette in der gesamten App.",
  },

  // -------------------------
  // Library Page
  // -------------------------
  vocabulary: {
    heading: "Dein Wortschatz",
    introduction: "Alle Wörter, die du unterwegs aufgeschnappt hast.",
    review: {
      start: "Wörter wiederholen",
      originalAnswer: "Im Originaltext",
      multipleChoice: "Multiple Choice",
      correctChoice: "Richtig",
      incorrectChoice: "Deine Antwort war falsch",
      contextualRecall: "Erinnern im Kontext",
      listeningRecall: "Hörverständnis",
      listeningPrompt: "Schreib, was du hörst",
      checkAnswer: "Antwort prüfen",
      youTyped: "Deine Eingabe",
      hearInContext: "Im Kontext hören",
      fillBlank: "Lückentext",
      reverseRecall: "Umgekehrtes Erinnern",
      blankPrompt: "Welches Wort oder welche Wendung steht im Originaltext?",
      reversePrompt: "Wie lautet die Grundform auf {language}?",
      showAnswer: "Antwort anzeigen",
      hint: "Satz als Hinweis",
      blank: "Lücke",
      prompt: "Was bedeutet dieses Wort hier?",
      expressionPrompt: "Was bedeutet der Ausdruck hier?",
      progress: "Wiederholungsfortschritt",
      meaning: "Bedeutung im Kontext",
      show: "Bedeutung anzeigen",
      again: "Erneut wiederholen",
      gotIt: "Gewusst",
      requeued: "Kommt noch einmal dran",
      complete: "Wiederholung abgeschlossen",
      reviewedOne: "Du hast {count} Eintrag wiederholt.",
      reviewedMany: "Du hast {count} Einträge wiederholt.",
      back: "Zurück zum Wortschatz",
    },
    meanings: "Bedeutungen",
    meaningCount: "{count} Bedeutungen",
    moreMeanings: "+{count} weitere",
    contexts: "{count} Kontexte",
    previousContext: "Vorheriger Kontext",
    nextContext: "Nächster Kontext",
    inContext: "Im Kontext",
    usage: "Gebrauch",
    usageAndExamples: "Verwendung und Beispiele",
    search: "Wortschatz durchsuchen",
    loading: "Gespeicherte Wörter werden geladen",
    mostRecentlySaved: "Neueste Speicherungen zuerst",
    leastRecentlySaved: "Älteste Speicherungen zuerst",
    language: "Sprache",
    word: "Wort",
    book: "Buch",
    grid: "Raster",
    initial: "Nach Anfangsbuchstaben suchen",
    previousWord: "Vorheriges Wort",
    nextWord: "Nächstes Wort",
    undo: "Entfernen rückgängig machen",
    oneWord: "{count} gespeichertes Wort",
    manyWords: "{count} gespeicherte Wörter",
    empty: "Markiere ein Wort beim Lesen mit einem Stern, um es hier zu speichern.",
    noMatches: "Kein gespeichertes Wort entspricht diesen Filtern.",
    clearFilters: "Filter zurücksetzen",
    loadError: "Dein Wortschatz konnte nicht geladen werden.",
  },
  library: {
    // ---- ( General UI )
    all: "Alle",
    texts: "Texte",
    otherReadings: "Weitere gespeicherte Lektüren",
    savedReadings: "Gespeicherte Lektüren",
    readInAnotherLanguage: "In einer anderen Sprache lesen",
    startNewReading: "Eine neue Lektüre beginnen",
    translations: "Übersetzungen",
    glossary: "Wortschatz",
    heading: "Deine Bibliothek",
    introduction: "Alles, was du gerade liest, an einem Ort.",
    continueReading: "Weiterlesen",
    continue: "Weiter",
    continueIn: "Weiter auf",
    loading: "Wird geladen",
    searchLibrary: "Bibliothek durchsuchen...",
    personalOnly: "Nur meine Texte",
    noPersonalTexts: "Du hast noch keine eigenen Texte in deiner Bibliothek.",
    sortBy: "Sortieren nach",
    alphabeticalAscending: "A bis Z",
    alphabeticalDescending: "Z bis A",
    flipAlphabeticalOrder: "{direction} sortieren",
    sortGlossary: "Wortschatz sortieren",
    mostRecentlyRead: "Neueste Lektüren zuerst",
    leastRecentlyRead: "Älteste Lektüren zuerst",
    originalLanguage: "Originalsprache",
    recentlyAdded: "Zuletzt hinzugefügt",
    loadFailed: "Deine Bibliothek konnte nicht geladen werden. Versuche es erneut.",
    noRecent: "Noch keine zuletzt gelesenen Dokumente.",
    viewLibrary: "Bibliothek ansehen",
    recentlyRead: "Zuletzt gelesen",
    wordAZ: "Wort (A-Z)",
    languageAZ: "Sprache (A-Z)",
    documentTitleAZ: "Dokumenttitel (A-Z)",
    empty: "Beginne ein Buch aus dem Katalog oder füge deinen eigenen Text hinzu. Hier kannst du später weiterlesen.",
    noSearchResults: "Keine Dokumente entsprechen deiner Suche.",
    oneDocument: "{count} Dokument",
    manyDocuments: "{count} Dokumente",
    openText: "Text öffnen",
    retranslate: "Neu übersetzen",
    refreshing: "Deine Übersetzung wird aktualisiert…",
    retranslateFailed: "Neuübersetzung konnte nicht gestartet werden.",
    moreOptions: "Weitere Optionen",
    rename: "Umbenennen",
    author: "Autor",
    title: "Titel",
    documentTitle: "Dokumenttitel",
    renameFailed: "Das Dokument konnte nicht umbenannt werden.",
    deleteFromLibrary: "Aus der Bibliothek löschen",
    textAndTranslations: "Text und alle Übersetzungen",
    deleteTextDetail: "Der Text, alle Übersetzungen und der zugehörige Lesefortschritt werden aus deiner Bibliothek gelöscht.",
    deleteUploadDetail: "Wenn du diesen Text löschst, werden deine Übersetzungen, dein Lesefortschritt und die daraus gespeicherten Vokabeln dauerhaft gelöscht.",
    deleteTranslationDetail: (lang: string) => `Die Übersetzung auf ${lang} und der zugehörige Lesefortschritt werden aus deiner Bibliothek gelöscht.`,
    translationsLoadFailed: "Die Übersetzungen konnten nicht geladen werden.",
    deleteFailed: "Löschen fehlgeschlagen. Bitte versuche es erneut.",
    cancel: "Abbrechen",
    delete: "Löschen",
    addTranslation: "Übersetzung hinzufügen",
    addTranslationFailed: "Die Übersetzung konnte nicht hinzugefügt werden. Versuche es erneut.",
    translateInto: "Übersetzen ins…",
    noTranslationsYet: "Noch keine Übersetzungen",
    progress: "Fortschritt",
    back: "Zurück",
    from: "aus",
    close: "Schließen",
    original: "Original",
    translation: "Übersetzung",
    pageAbbrev: "S.",
    of: "von",
    pages: "Seiten",
    documentCover: "Dokumentcover",
    error: "Fehler",
  }
} satisfies MessagesSchema;

// =========================
// ( Italian )
// =========================
export const it = {
  home: homeMessages.it,
  // -------------------------
  // Languages
  // -------------------------
  langs: {
    pt: "Portoghese",
    ja: "Giapponese",
    ko: "Coreano",
    ar: "Arabo",
    en: "Inglese",
    es: "Spagnolo",
    fr: "Francese",
    de: "Tedesco",
    it: "Italiano",
  },

  // -------------------------
  // Navigation Bar
  // -------------------------
  nav: {
    home: "Home",
    lightMode: "Passa alla modalità chiara",
    darkMode: "Passa alla modalità scura",
    browse: "Sfoglia",
    library: "Biblioteca",
    reader: "Lettura",
    preferences: "Preferenze",
    signIn: "Accedi",
  },

  // -------------------------
  // Upload Page
  // -------------------------
  browse: {
    heading: "Il catalogo",
    browseCatalog: "Sfoglia il catalogo",
    introduction: "Scegli qualcosa che ti faccia uscire un po’ dalla tua zona di comfort.",
    hiddenSearchMatches: "I filtri nascondono libri che corrispondono alla ricerca.",
    showAllMatches: "Mostra tutti i risultati",
    addText: "Aggiungi un tuo testo",
    signInToAdd: "Accedi per aggiungere un testo",
    booksLabel: "Libri del catalogo",
    searchLabel: "Cerca nel catalogo",
    searchHint: "Titolo, autore o genere",
    allBooks: "Tutti i libri",
    allBooksIn: "Tutti i libri in",
    languageFilters: "Filtri per lingua",
    noReferenceMatches: "Nessuna di queste edizioni offre un riferimento in {language}.",
    readingLanguage: "Lingua di lettura",
    pages: "Pagine",
    hideLibraryBooks: "Nascondi i libri della mia biblioteca",
    searchCatalog: "Cerca nel catalogo...",
    noSearchResults: "Nessun libro corrisponde alla ricerca.",
    emptyLibraryFilter: "Nessuna edizione al di fuori della tua biblioteca corrisponde a questi filtri.",
    includeLibraryBooks: "Includi i libri della mia biblioteca",
    inLibrary: "Nella tua biblioteca",
    readingEditions: "Edizioni disponibili",
    originalLanguage: "Lingua originale: {language}",
    allLanguages: "Tutte le lingue",
    originalsOnly: "Solo originali",
    originals: "Originali in {language}",
    oneBook: "{count} libro",
    manyBooks: "{count} libri",
    groupBy: "Raggruppa per",
    noGrouping: "Nessun gruppo",
    originalLanguageGroup: "Lingua originale",
    byGenre: "Genere",
    byLanguage: "Per lingua",
    display: "Visualizzazione libri",
    covers: "Copertine",
    compactList: "Elenco compatto",
    empty: "Nessun libro corrisponde a questa selezione.",
    collapse: "Riduci lo scaffale",
    viewAll: "Mostra tutti",
    reference: "Lingua di riferimento",
    opening: "Apertura…",
    signInRequired: "Accedi per iniziare a leggere.",
    unavailable: "Il lettore non è disponibile.",
    openFailed: "Impossibile aprire questa edizione.",
    requestFailed: "Impossibile raggiungere il lettore. Riprova.",
    createFailed: "Impossibile iniziare la lettura. Riprova.",
    moreFilters: "Altro",
    formLabel: "Forma",
    clearFilters: "Cancella filtri",
    noFilteredBooks: "Nessun libro corrisponde a questi filtri.",
    genres: {
      "Novels": "Romanzi",
      "Collections": "Raccolte",
      "Novellas": "Romanzi brevi",
      "Plays": "Teatro",
      "Adventure": "Avventura",
      "Mystery": "Mistero",
      "Horror": "Orrore",
      "Comedy": "Commedia",
      "Romance": "Romantico",
      "Literary fiction": "Narrativa letteraria",
      "Drama": "Dramma",
      "Fairy tales": "Fiabe",
      "Fantasy": "Fantasy",
      "Gothic": "Letteratura gotica",
      "Satire": "Satira",
      "Historical fiction": "Narrativa storica",
      "Science fiction": "Fantascienza",
      "Short stories": "Racconti brevi",
      "Other": "Altro",
    },
  },

  upload: {
    hero: "Nuova lettura",
    heroInfo: "Trova un libro, carica un file o inserisci del testo per iniziare.",
    sourceLang: "Parlo {language}",
    targetLang: "Voglio leggere in {language}",
    swapLanguages: "Scambia lingue",
    select: "Seleziona",
    startReading: "Inizia a leggere",
    textLanguage: "Lingua del testo",
    translateTo: "Traduci in",
    progress: {
      downloadingBook: "Download del libro…",
      preparingUpload: "Preparazione del caricamento…",
      uploadingDocument: "Caricamento del documento…",
      preparingPages: "Preparazione delle pagine…",
      savingText: "Salvataggio del testo…",
      openingReader: "Apertura del lettore…",
    },
    tabs: {
      importEbook: "Trova un libro",
      uploadFile: "Carica un file",
      pasteText: "Inserisci testo",
    },
    importEbook: {
      searchBy: "Cerca per titolo o autore",
      language: "Lingua",
      searchGutenberg: "Cerca un libro o autore",
      searching: "Ricerca di libri…",
      booksFound: "Libri trovati",
      bookFound: "Libro trovato",
      importedBook: "Ebook importato",
      searchFailed: "La ricerca dei libri non è riuscita. Riprova.",
      downloads: "Download",
      translatedBy: "Traduzione di",
      showing: "Mostrati",
      prev: "Prec.",
      next: "Succ.",
    },
    uploadFile: {
      choose: "Scegli un file",
      dropHint: "o trascina qui un file",
      change: "Cambia",
      remove: "Rimuovi",
      unsupported: "Scegli un file TXT, EPUB o PDF.",
    },
    pasteText: {
      expand: "Espandi il campo di testo",
      collapse: "Riduci il campo di testo",
      pasteOrType: "Incolla o scrivi qui il tuo testo...",
    },
  },

  // -------------------------
  // Reader Page
  // -------------------------
  reader: {
    listen: {
      settings: "Impostazioni di ascolto",
      speed: "Velocità di riproduzione",
      voice: { heading: "Voce", female: "Femminile", male: "Maschile" },
      toggle: "Ascolta",
      heading: { click: "Fai clic per ascoltare", tap: "Tocca per ascoltare" },
      instruction: "Seleziona il testo per ascoltarlo",
      error: "Audio non disponibile. Seleziona il testo per riprovare.",
      unavailable: "Audio non disponibile. Riprova.",
      busy: "Il servizio di pronuncia è occupato. Riprova tra poco.",
    },
    // ---- ( Blur-mode Toggle )
    blurModeToggle: {
      header: {
        prefix: "Attiva/disattiva la visibilità del testo",
        highlight: "originale",
        suffix: "per",
      },
      word: "Parola",
      sentence: "Frase",
      paragraph: "Paragrafo",
    },
    
    // ---- ( Help Popover )
    helpPopover: {
      header: "Navigazione e Interazioni",
      helpLabel: "Aiuto",
      touch: {
        label: "Comandi touch",
        swipe: "Scorri verso sinistra per passare alla pagina successiva o verso destra per tornare alla precedente.",
        alignment: "Allineamento parole",
        highlight: "Tocca una parola per evidenziare la traduzione. Toccala di nuovo o tocca altrove per togliere l’evidenziazione.",
        controls: "Comandi · {language}",
        definition: "Tieni premuta una parola per vedere la definizione.",
        listen: "Con {icon}Ascolta attivo, tocca il testo per sentirlo.",
        blur: "Con {icon}Sfocatura attiva, tocca il testo per mostrarlo o nasconderlo.",
      },
      shortcutsLabel: "Scorciatoie da tastiera",
      shortcutsBlur: "Controlli di sfocatura",
      // -- Page navigation
      pageNav: {
        header: "Navigazione delle pagine",
        prevPage: "Pagina precedente",
        nextPage: "Pagina successiva",
      },
      // -- Reveal / hide original text
      sourceNav: {
        header: {
          prefix: "Mostra / nascondi il testo",
          highlight: "originale",
          suffix: "",
        },
        revealSent: "Mostra frase",
        hideSent: "Nascondi frase",
        revealPar: "Mostra paragrafo",
        hidePar: "Nascondi paragrafo",
      },
      // -- Click original words to toggle visibility
      sourceClick: {
        header: {
          prefix: "Fai clic sulle parole dell'",
          highlight: "originale",
          suffix: "per attivare/disattivare la visibilità",
        },
        toggleVis: "Attiva/disattiva visibilità",
      },
      // -- Click translated words for info
      targetClick: {
        header: {
          prefix: "Fai clic sulle parole",
          highlight: "tradotte",
          suffix: "per informazioni",
        },
        defineAndExplain: "Definizione e spiegazione",
        close: "Chiudi",
      },
      // -- Click IPA to hear pronunciation
      ipaClick: {
        header: {
          prefix: "Fai clic su",
          highlight: "IPA",
          suffix: "per ascoltare la pronuncia",
        },
        playPronunciation: "Riproduci pronuncia",
      },
    },

    // ---- ( Annotation Card )
    annotationCard: {
      dictionary: "Dizionario",
      alignedWith: "Allineato con",
      usedHere: "Qui significa",
      otherMeaning: "Mostra {n} altro significato",
      otherMeanings: "Mostra {n} altri significati",
      fewer: "Mostra meno significati",
      word: "Parola",
      noEntry: "Nessuna voce per questa forma.",
      inSentence: "In questa frase",
      explain: "Spiega nel contesto",
      explaining: "Lettura della frase…",
      retryExplain: "Riprova",
      explainError: "Impossibile caricare la spiegazione.",
      saveError: "Impossibile aggiornare il vocabolario.",
      details: "Dettagli",
      lookingUp: "Ricerca della definizione",
      pronounceWord: "Ascolta la parola",
      stopPronunciation: "Interrompi la pronuncia",
      playSentence: "Ascolta la frase",
      playExample: "Ascolta l’esempio",
      stopExample: "Interrompi la lettura",
      examples: "Esempi",
      baseForm: "Da",
      sentence: "Frase",
      paragraph: "Paragrafo",
      saveToGlossary: "Salva nel vocabolario",
      removeFromGlossary: "Rimuovi dal vocabolario",
      savedToGlossary: "«{word}» salvato nel vocabolario",
      definition: "Definizione",
      defUnavailable: "Definizione non disponibile",
    },

    // ---- ( General UI )
    general: {
      maximizeReader: "Ingrandisci il lettore",
      restoreReader: "Ripristina le dimensioni del lettore",
      expandText: "Espandi testo",
      openPanel: "Apri pannello",
      closePanel: "Chiudi pannello",
      showStudy: "Mostra il testo di studio",
      hideStudy: "Nascondi il testo di studio",
      loadingPage: "Caricamento della pagina…",
      showReference: "Mostra il testo di riferimento",
      hideReference: "Nascondi il testo di riferimento",
      page: "Pagina",
    },
    toc: {
      contents: "Contenuti",
      closeContents: "Chiudi il sommario",
      tableOfContents: "Indice",
      readingProgress: "Avanzamento lettura",
      of: "di",
      pageSingleAbbrev: "p.",
      pageRangeAbbrev: "pp.",
      goToPage: "Vai alla pagina",
      go: "Vai",
      untitledDocument: "Documento senza titolo",
    },
    footer: {
      retranslatePage: "Ritraduci questa pagina",
      blur: "Sfocatura",
      blurSettingsLabel: "Impostazioni di sfocatura",
      blurHeading: { click: "Clic per alternare la sfocatura", tap: "Tocca per alternare la sfocatura" },
      blurInstruction: "Seleziona il testo per mostrarlo o nasconderlo",
      swapSourceTarget: "Inverti la direzione di studio per questo libro",
      translating: "Traduzione in corso…",
      aligning: "Allineamento delle parole…",
      complete: "Allineamento completato",
      alignFailed: "Impossibile caricare le evidenziazioni.",
      translationFailed: "Impossibile caricare la traduzione.",
      saveFailed: "Impossibile salvare la traduzione.",
      retry: "Riprova",
      swapSaveError: "Impossibile salvare la direzione di lettura. Riprova.",
      practice: "Impara nuove parole",
      newWords: "nuove parole",
      noPracticeItems: "Non ci sono ancora parole da praticare in questa pagina.",
      practiceComplete: "Hai praticato tutte le parole disponibili in questa pagina.",
      practiceMoreWords: "Pratica altre parole",
    },
  },

  // -------------------------
  // Preferences Page
  // -------------------------
  preferences: {
    badgePersonalize: "Personalizza",
    heroInfo: "Imposta le lingue predefinite e l'aspetto che Babeling deve usare ogni volta che inizi una nuova sessione di lettura.",
    summarySource: "Origine",
    summaryTarget: "Destinazione",
    summaryTheme: "Tema",
    languageDefaultsTitle: "Lingue predefinite",
    languageDefaultsInfo: "Queste selezioni precompilano l'app per futuri caricamenti, sessioni di lettura e testo dell'interfaccia.",
    preferredSourceLabel: "Lingua di origine preferita",
    preferredSourceDescription: "Scegli la lingua in cui di solito inizia il tuo testo originale.",
    preferredTargetLabel: "Lingua di destinazione preferita",
    preferredTargetDescription: "Imposta la lingua di traduzione che vuoi trovare preselezionata più spesso.",
    interfaceLanguageLabel: "Lingua dell'interfaccia",
    interfaceLanguageDescription: "Questo cambia menu, controlli ed etichette in tutta l'app.",
    appearanceTitle: "Aspetto",
    appearanceInfo: "Mantieni l'interfaccia sincronizzata con il tuo dispositivo oppure fissala su un tema specifico.",
    readingSettings: "Impostazioni di lettura",
    readerSizeLabel: "Dimensione carattere",
    readerWidthLabel: "Larghezza della pagina",
    readerWidths: ["Molto stretta", "Stretta", "Standard", "Larga", "Molto larga"],
    fontLabel: "Carattere",
    pageStyleLabel: "Stile pagina",
    readerThemeAuto: "Auto",
    followAppTheme: "Segui il tema dell’app",
    pageStyles: { softWhite: "Chiaro", paper: "Carta", dark: "Scuro" },
    serif: "Con grazie",
    sansSerif: "Senza grazie",
    readerFontLabel: "Carattere di lettura",
    readerFontDescription: "Scegli il carattere per entrambi i riquadri di lettura.",
    readerFontError: "Impossibile salvare il carattere. Riprova.",
    quickSwitchTitle: "Cambio rapido chiaro/scuro",
    quickSwitchDescription: "Usa l'interruttore per cambi rapidi oppure scegli sotto una modalità fissa.",
    noPreference: "Nessuna preferenza",
    auto: "Auto",
    themeSystem: "Sistema",
    themeLight: "Chiaro",
    themeDark: "Scuro",
    themeSystemDescription: "Segui automaticamente la preferenza del tuo computer o telefono.",
    themeLightDescription: "Mantieni la palette più calda in modalità chiara a ogni visita.",
    themeDarkDescription: "Usa la palette scura ad alto contrasto in tutta l'app.",
  },

  // -------------------------
  // Library Page
  // -------------------------
  vocabulary: {
    heading: "Il tuo vocabolario",
    introduction: "Tutte le parole che hai imparato strada facendo.",
    review: {
      start: "Ripassa le parole",
      originalAnswer: "Nel testo originale",
      multipleChoice: "Scelta multipla",
      correctChoice: "Risposta corretta",
      incorrectChoice: "Risposta errata",
      contextualRecall: "Richiamo contestuale",
      listeningRecall: "Richiamo uditivo",
      listeningPrompt: "Scrivi quello che senti",
      checkAnswer: "Verifica risposta",
      youTyped: "Hai scritto",
      hearInContext: "Ascolta nel contesto",
      fillBlank: "Completa la frase",
      reverseRecall: "Richiamo inverso",
      blankPrompt: "Quale parola o espressione ha usato l’autore?",
      reversePrompt: "Qual è la forma del dizionario in {language}?",
      showAnswer: "Mostra risposta",
      hint: "Frase di aiuto",
      blank: "spazio vuoto",
      prompt: "Che cosa significa qui questa parola?",
      expressionPrompt: "Che cosa significa qui l’espressione?",
      progress: "Avanzamento del ripasso",
      meaning: "Significato nel contesto",
      show: "Mostra il significato",
      again: "Ripassa di nuovo",
      gotIt: "Ricordato",
      requeued: "Tornerà più avanti",
      complete: "Ripasso completato",
      reviewedOne: "Hai ripassato {count} voce.",
      reviewedMany: "Hai ripassato {count} voci.",
      back: "Torna al vocabolario",
    },
    meanings: "Significati",
    meaningCount: "{count} significati",
    moreMeanings: "+{count} altri",
    contexts: "{count} contesti",
    previousContext: "Contesto precedente",
    nextContext: "Contesto successivo",
    inContext: "Nel contesto",
    usage: "Uso",
    usageAndExamples: "Uso ed esempi",
    search: "Cerca nel vocabolario",
    loading: "Caricamento delle parole salvate",
    mostRecentlySaved: "Salvate più di recente",
    leastRecentlySaved: "Salvate meno di recente",
    language: "Lingua",
    word: "Parola",
    book: "Libro",
    grid: "Griglia",
    initial: "Sfoglia per iniziale",
    previousWord: "Parola precedente",
    nextWord: "Parola successiva",
    undo: "Annulla rimozione",
    oneWord: "{count} parola salvata",
    manyWords: "{count} parole salvate",
    empty: "Durante la lettura, seleziona la stella accanto a una parola per salvarla qui.",
    noMatches: "Nessuna parola salvata corrisponde a questi filtri.",
    clearFilters: "Cancella filtri",
    loadError: "Impossibile caricare il tuo vocabolario.",
  },
  library: {
    // ---- ( General UI )
    all: "Tutto",
    texts: "Testi",
    otherReadings: "Altre letture salvate",
    savedReadings: "Letture salvate",
    readInAnotherLanguage: "Leggi in un’altra lingua",
    startNewReading: "Inizia una nuova lettura",
    translations: "Traduzioni",
    glossary: "Vocabolario",
    heading: "La tua biblioteca",
    introduction: "Tutto quello che stai leggendo, in un unico posto.",
    continueReading: "Continua a leggere",
    continue: "Continua",
    continueIn: "Continua in",
    loading: "Caricamento",
    searchLibrary: "Cerca nella biblioteca...",
    personalOnly: "Solo i miei testi",
    noPersonalTexts: "Non hai ancora testi personali nella tua biblioteca.",
    sortBy: "Ordina per",
    alphabeticalAscending: "dalla A alla Z",
    alphabeticalDescending: "dalla Z alla A",
    flipAlphabeticalOrder: "Ordina {direction}",
    sortGlossary: "Ordina vocabolario",
    mostRecentlyRead: "Letti più di recente",
    leastRecentlyRead: "Letti meno di recente",
    originalLanguage: "Lingua originale",
    recentlyAdded: "Aggiunti di recente",
    loadFailed: "Impossibile caricare la tua biblioteca. Riprova.",
    noRecent: "Nessun documento recente.",
    viewLibrary: "Vai alla biblioteca",
    recentlyRead: "Letture recenti",
    wordAZ: "Parola (A-Z)",
    languageAZ: "Lingua (A-Z)",
    documentTitleAZ: "Titolo del testo (A-Z)",
    empty: "Inizia un libro dal catalogo o aggiungi un tuo testo. Qui potrai riprendere la lettura da dove eri rimasto.",
    noSearchResults: "Nessun documento corrisponde alla ricerca.",
    oneDocument: "{count} documento",
    manyDocuments: "{count} documenti",
    openText: "Apri testo",
    retranslate: "Ritraduci",
    refreshing: "Aggiornamento della traduzione…",
    retranslateFailed: "Impossibile avviare la ritraduzione.",
    moreOptions: "Altre opzioni",
    rename: "Rinomina",
    author: "Autore",
    title: "Titolo",
    documentTitle: "Titolo del documento",
    renameFailed: "Impossibile rinominare il documento.",
    deleteFromLibrary: "Elimina dalla biblioteca",
    textAndTranslations: "Testo e tutte le traduzioni",
    deleteTextDetail: "Il testo, tutte le sue traduzioni e i relativi progressi di lettura verranno eliminati dalla tua biblioteca.",
    deleteUploadDetail: "Eliminando questo testo perderai definitivamente le tue traduzioni, i progressi di lettura e i vocaboli salvati da questo testo.",
    deleteTranslationDetail: (lang: string) => `La traduzione in ${lang.toLocaleLowerCase()} e i relativi progressi di lettura verranno eliminati dalla tua biblioteca.`,
    translationsLoadFailed: "Impossibile caricare le traduzioni.",
    deleteFailed: "Eliminazione non riuscita. Riprova.",
    cancel: "Annulla",
    delete: "Elimina",
    addTranslation: "Aggiungi traduzione",
    addTranslationFailed: "Impossibile aggiungere la traduzione. Riprova.",
    translateInto: "Traduci in…",
    noTranslationsYet: "Nessuna traduzione ancora",
    progress: "Avanzamento",
    back: "Indietro",
    from: "da",
    close: "Chiudi",
    original: "Originale",
    translation: "Traduzione",
    pageAbbrev: "p.",
    of: "di",
    pages: "pagine",
    documentCover: "Copertina del documento",
    error: "Errore",
  }
} satisfies MessagesSchema;


// =========================
// ( messages, UiLang )
// -- Export all messages together keyed by UiLang
// =========================
export const messages = {
  ar,
  pt,
  en,
  es,
  fr,
  de,
  it,
} as const satisfies Record<UiLang, MessagesSchema>;

export type UploadMessages = MessagesSchema["upload"];
export type LangLabels = (typeof messages)[UiLang]["langs"];

/**************************
 * `getUiLangsMap()`
 * -- Given a selected UI lang, returns the code -> label mapping in that language
 * 
 * @param uiLang - Selected UI language code (e.g., "en", "es", "fr", ...)
 * @returns Mapping from lang code -> label in given UI language
 **************************/
export function getUiLangsMap(
  uiLang: UiLang,
) {
  return UI_LANGS.map(code => ({
    code,
    label: messages[uiLang].langs[code],
  }))
}

/**************************
 * `getLangLabel()`
 * -- Return the localized language name when available / fall back to the code
 **************************/
export function getLangLabel(
  code: string,
  langs: Record<UiLang, string> & Partial<Record<TextLang, string>>,
) {
  return isContentLanguage(code) ? langs[code] ?? LANGUAGES[code].native : code;
}

/**************************
 * `toUiLang()`
 * -- Converts a string to a UiLang if supported, otherwise returns "en"
 **************************/
export function toUiLang(value: string) {
  return value && isUiLang(value) ? value : "en";
}
