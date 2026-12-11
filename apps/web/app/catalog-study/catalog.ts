// Sample Spanish-reading shelf drawn from scripts/launch_catalog.json.
export type Book = {
  id: string;
  title: string;
  author: string;
  genre: string;
  original: string;
  short: boolean;
  cover: string;
  note: string;
};

const collection: Omit<Book, "cover">[] = [
  { id: "don-quijote", title: "Don Quijote de la Mancha", author: "Miguel de Cervantes", genre: "Adventure", original: "Spanish", short: false, note: "A country gentleman takes to the road with a homemade suit of armor, a patient squire, and an imagination equal to any windmill." },
  { id: "cuentos-de-la-selva", title: "Cuentos de la selva", author: "Horacio Quiroga", genre: "Short stories", original: "Spanish", short: true, note: "Eight animal stories set in the South American jungle. A giant tortoise, a talkative parrot, and a family of coatis each get their turn." },
  { id: "lazarillo", title: "Lazarillo de Tormes", author: "Anonymous", genre: "Satire", original: "Spanish", short: true, note: "Lázaro looks back on a childhood spent moving between masters, learning how much ingenuity it takes to get a meal." },
  { id: "leyendas", title: "Leyendas", author: "Gustavo Adolfo Bécquer", genre: "Short stories", original: "Spanish", short: true, note: "Old churches, ruined castles, and moonlit woods become the settings for encounters with the uncanny." },
  { id: "treasure-island", title: "La isla del tesoro", author: "Robert Louis Stevenson", genre: "Adventure", original: "English", short: false, note: "An old sailor leaves behind a map. For Jim Hawkins, it opens the way to buried treasure and a voyage with Long John Silver." },
  { id: "frankenstein", title: "Frankenstein", author: "Mary Shelley", genre: "Gothic", original: "English", short: false, note: "A young scientist gives life to a creature he cannot bring himself to welcome. Both tell their side of the story." },
  { id: "alice-in-wonderland", title: "Alicia en el país de las maravillas", author: "Lewis Carroll", genre: "Fantasy", original: "English", short: true, note: "A white rabbit with a pocket watch leads Alice into a world where conversation follows its own curious rules." },
  { id: "christmas-carol", title: "Cuento de Navidad", author: "Charles Dickens", genre: "Fantasy", original: "English", short: true, note: "In a single winter night, Ebenezer Scrooge sees his own life from three very different points of view." },
  { id: "sherlock-holmes", title: "Las aventuras de Sherlock Holmes", author: "Arthur Conan Doyle", genre: "Mystery", original: "English", short: true, note: "Watson recounts twelve of Holmes’s cases, each a self-contained mystery that starts with a visitor or an unexpected clue." },
  { id: "jekyll-and-hyde", title: "El extraño caso del Dr. Jekyll y Mr. Hyde", author: "Robert Louis Stevenson", genre: "Gothic", original: "English", short: true, note: "A London lawyer follows a trail of disturbing incidents back to the locked door of an old friend’s laboratory." },
];

export const books: Book[] = collection.map((book) => ({ ...book, cover: `/catalog-study/${book.id}.webp` }));
