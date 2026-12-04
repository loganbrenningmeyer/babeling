/* Fictional saved positions and original prototype jackets for the same collection in all four drafts. */
const LibraryData = (() => {
  const titles = [
    ["candide", "Candide", "Voltaire", "Chapter V", 84, [["en", "French", "English", 37], ["es", "French", "Spanish", 12]], ["#21383e", "#e7c994", ["Candide"], "sun"]],
    ["prince", "Le Petit Prince", "Antoine de Saint-Exupéry", "Chapter VIII", 96, [["en", "French", "English", 24]], ["#cec7ad", "#263d50", ["Le Petit", "Prince"], "planet"]],
    ["verne", "Le Tour du monde en quatre-vingts jours", "Jules Verne", "Chapter IV", 216, [["en", "French", "English", 31]], ["#a85a39", "#fff0c9", ["Le Tour du", "monde en", "quatre-vingts", "jours"], "world"]],
    ["quijote", "Don Quijote de la Mancha", "Miguel de Cervantes", "Part I · Chapter II", 392, [["en", "Spanish", "English", 18]], ["#d8bf83", "#573629", ["Don Quijote", "de la Mancha"], "mill"]],
    ["citta", "Le città invisibili", "Italo Calvino", "Cities & Memory", 165, [["en", "Italian", "English", 78]], ["#314843", "#f2dcb0", ["Le città", "invisibili"], "city"]],
    ["verwandlung", "Die Verwandlung", "Franz Kafka", "Part I", 72, [["fr", "German", "French", 16]], ["#c3cec9", "#242c35", ["Die", "Verwandlung"], "door"]],
    ["orlando", "Orlando", "Virginia Woolf", "Chapter III", 228, [["es", "English", "Spanish", 108]], ["#5e4260", "#f0d6bf", ["Orlando"], "moon"]],
    ["demachado", "Dom Casmurro", "Machado de Assis", "Chapter XV", 234, [["es", "Portuguese", "Spanish", 49]], ["#434b63", "#e6c48b", ["Dom", "Casmurro"], "arch"]],
    ["poe", "The Fall of the House of Usher", "Edgar Allan Poe", "Opening", 36, [["de", "English", "German", 0]], ["#b2a591", "#313537", ["The Fall of the", "House of Usher"], "house"]],
    ["neruda", "Veinte poemas de amor y una canción desesperada", "Pablo Neruda", "Poem 20", 80, [["en", "Spanish", "English", 72]], ["#7f4543", "#efd4ae", ["Veinte poemas", "de amor y una", "canción", "desesperada"], "waves"]],
    ["perrault", "Contes de Perrault", "Charles Perrault", "Le Petit Chaperon rouge", 112, [["en", "French", "English", 0]], null],
  ];

  function jacket(author, [paper, ink, lines, motif]) {
    const canvas = document.createElement("canvas");
    canvas.width = 240;
    canvas.height = 340;
    const pen = canvas.getContext("2d");
    pen.fillStyle = paper;
    pen.fillRect(0, 0, 240, 340);
    pen.fillStyle = "#211a181d";
    pen.fillRect(0, 0, 8, 340);
    pen.strokeStyle = ink;
    pen.fillStyle = ink;
    pen.globalAlpha = 0.6;
    pen.strokeRect(15.5, 13.5, 210, 312);
    pen.globalAlpha = 1;
    pen.textAlign = "center";
    pen.font = "10px system-ui";
    pen.fillText(author.toUpperCase(), 121, 39, 188);
    const lineHeight = lines.length > 2 ? 27 : 36;
    pen.font = `${lines.length > 2 ? 26 : 35}px Georgia`;
    lines.forEach((line, index) => pen.fillText(line, 121, 88 + index * lineHeight, 183));
    pen.save();
    pen.translate(121, lines.length > 2 ? 245 : 220);
    pen.scale(0.88, 0.88);
    pen.lineWidth = 1.6;

    function path(points) {
      pen.beginPath();
      points.forEach(([x, y]) => pen.lineTo(x, y));
      pen.stroke();
    }

    function oval(x, y, rx, ry, angle = 0) {
      pen.beginPath();
      pen.ellipse(x, y, rx, ry, angle, 0, Math.PI * 2);
      pen.stroke();
    }

    const spokes = (count, inner, outer) => {
      for (let i = 0; i < count; i++) {
        const angle = i * Math.PI * 2 / count;
        path([[Math.cos(angle) * inner, Math.sin(angle) * inner], [Math.cos(angle) * outer, Math.sin(angle) * outer]]);
      }
    };
    switch (motif) {
      case "sun":
        oval(0, 0, 22, 22);
        oval(0, 0, 28, 28);
        spokes(24, 34, 43);
        break;
      case "planet":
        oval(0, 0, 25, 25);
        oval(0, 0, 58, 13, -0.43);
        for (const [x, y] of [[-47, -29], [42, 27], [25, -42]]) {
          path([[x - 4, y], [x + 4, y]]);
          path([[x, y - 4], [x, y + 4]]);
        }
        break;
      case "world":
        oval(0, 0, 47, 47);
        oval(0, 0, 24, 47);
        oval(0, 0, 47, 20);
        path([[-46, 0], [47, 0]]);
        path([[0, -46], [0, 47]]);
        break;
      case "mill":
        path([[-53, 34], [53, 34]]);
        path([[-16, 34], [-11, -10], [11, -10], [16, 34]]);
        oval(0, -10, 5, 5);
        for (const angle of [-0.7, 0.88, 2.44, 4.02]) {
          pen.save();
          pen.translate(0, -10);
          pen.rotate(angle);
          path([[6, 0], [39, 0], [39, -8], [13, -8], [13, 0]]);
          pen.restore();
        }
        break;
      case "city":
        path([[-60, 34], [60, 34]]);
        for (const [x, height, width] of [[-53, 18, 19], [-29, 56, 20], [0, 34, 24], [29, 48, 18]]) {
          pen.strokeRect(x, 34 - height, width, height);
          path([[x, 34 - height], [x + width / 2, 22 - height], [x + width, 34 - height]]);
          path([[x + width / 2, 42 - height], [x + width / 2, 26]]);
        }
        break;
      case "door":
        for (const size of [45, 35, 25, 15]) pen.strokeRect(-size, -size - 4, size * 2, 54 + size);
        oval(7, 11, 2, 2);
        break;
      case "moon":
        oval(0, 0, 42, 42);
        pen.beginPath();
        pen.moveTo(0, -42);
        pen.bezierCurveTo(-41, -28, -41, 28, 0, 42);
        pen.stroke();
        path([[-53, 0], [53, 0]]);
        path([[0, -53], [0, 53]]);
        break;
      case "arch":
        for (const size of [43, 32, 21]) {
          pen.beginPath();
          pen.moveTo(-size, 40);
          pen.lineTo(-size, 0);
          pen.arc(0, 0, size, Math.PI, 0);
          pen.lineTo(size, 40);
          pen.stroke();
        }
        break;
      case "house":
        path([[-56, 39], [56, 39]]);
        path([[-44, 39], [-44, -2], [-24, -26], [-3, -2], [9, -2], [26, -36], [44, -2], [44, 39]]);
        for (const x of [-31, -13, 19, 31]) pen.strokeRect(x, 9, 6, 15);
        break;
      case "waves":
        for (let row = 0; row < 6; row++) {
          const points = Array.from({ length: 41 }, (_, index) => {
            const x = (index - 20) * 2.5;
            return [x, Math.sin(index * 0.22 + row * 0.5) * 7 + (row - 2.5) * 10];
          });
          path(points);
        }
        break;
    }
    pen.restore();
    pen.globalAlpha = 0.64;
    pen.beginPath();
    pen.moveTo(101, 303);
    pen.lineTo(141, 303);
    pen.stroke();
    return canvas.toDataURL("image/png");
  }

  const books = titles.map(([id, title, author, chapter, total, records, art]) => ({
    id, title, author, chapter,
    cover: art ? jacket(author, art) : null,
    editions: records.map(([id, study, reference, page]) => ({
      id, study, reference, page, total, chapter: id === "es" && title === "Candide" ? "Chapter II" : chapter,
    })),
  }));

  return {
    books,
    vocabulary: [
      { book: "candide", word: "pourtant", language: "French", meaning: "yet, nevertheless", line: "Il était pourtant fort triste." },
      { book: "prince", word: "apprivoiser", language: "French", meaning: "to tame, to make familiar", line: "Qu’est-ce que signifie « apprivoiser » ?" },
      { book: "quijote", word: "andanza", language: "Spanish", meaning: "adventure, exploit", line: "Una nueva andanza." },
      { book: "verwandlung", word: "unruhig", language: "German", meaning: "restless, uneasy", line: "Aus unruhigen Träumen." },
      { book: "citta", word: "desiderio", language: "Italian", meaning: "desire, wish", line: "Le città e il desiderio." },
    ],
  };
})();
