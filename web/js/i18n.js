// The words of the app in English, Dutch and Romanian. Note names (C4, F#3, Bb2) are the same in every language.
// A message is a string with {values}, an object of plural forms (Intl.PluralRules picks one from values.count),
// or a function of the values. A key that a language does not have falls back to English.

const STORAGE_KEY = "piano-coach.lang";

/** Language code -> its name in that language. */
export const LANGUAGES = { en: "English", nl: "Nederlands", ro: "Română" };

const en = {
  "nav.label": "Practice mode",
  "mode.explore": "Explore",
  "mode.notes": "Note reading",
  "mode.songs": "Songs",
  "lang.label": "Language",
  "page.label": "Music",
  "staff.label": "Grand staff",
  "keyboard.label": "Keyboard",
  "status.starting": "Looking for your keyboard…",
  "status.ok": "{name} connected",
  "status.none": "No keyboard found. Check the USB cable and that the keyboard is on.",
  "status.denied": "MIDI is blocked for this page. Allow MIDI devices in the site settings (the icon left of the address), then reload.",
  "status.unsupported": "This browser has no Web MIDI. Open this page in Chrome.",
  "error.server": "the server answered {status}",
  "error.noScore": "no sheet music for this song ({status})",

  // Notes, the staff and intervals (notes.js)
  "clef.treble": "treble",
  "clef.bass": "bass",
  "ordinal": ({ n }) => `${n}${n === 1 ? "st" : n === 2 ? "nd" : n === 3 ? "rd" : "th"}`,
  "place.line": "line {n} of the {clef} staff",
  "place.space": "space {n} of the {clef} staff",
  "place.justAbove": "just above the {clef} staff",
  "place.justBelow": "just below the {clef} staff",
  "place.onLedgerAbove": "on the {ordinal} ledger line above the {clef} staff",
  "place.onLedgerBelow": "on the {ordinal} ledger line below the {clef} staff",
  "place.beyondLedgerAbove": "above the {ordinal} ledger line above the {clef} staff",
  "place.beyondLedgerBelow": "below the {ordinal} ledger line below the {clef} staff",
  "note.middleC": "Middle C.",
  "note.blackKey": "Black key. Also called {name}.",
  "note.lines": "The {clef} lines from the bottom: {letters}.",
  "note.spaces": "The {clef} spaces from the bottom: {letters}.",
  "interval.0": "unison",
  "interval.1": "minor 2nd",
  "interval.2": "major 2nd",
  "interval.3": "minor 3rd",
  "interval.4": "major 3rd",
  "interval.5": "perfect 4th",
  "interval.6": "tritone",
  "interval.7": "perfect 5th",
  "interval.8": "minor 6th",
  "interval.9": "major 6th",
  "interval.10": "minor 7th",
  "interval.11": "major 7th",
  "interval.12": "octave",
  "halfSteps": { one: "{count} half step", other: "{count} half steps" },
  "octaves": { one: "{count} octave", other: "{count} octaves" },
  "interval.count": "{interval} ({steps})",
  "interval.octaves": "{octaves} ({steps})",
  "interval.plus": "{interval} plus {octaves} ({steps})",

  // Explore
  "explore.prompt": "Play a key",
  "explore.help": "Its name and its place on the staff show here.",
  "explore.interval": "Interval: {name}.",
  "explore.chord": {
    one: "{count} key. Chord names come in a later step.",
    other: "{count} keys. Chord names come in a later step.",
  },

  // Note reading
  "notes.help": {
    one: "A note appears on the staff. Play that key. {count} note per round.",
    other: "A note appears on the staff. Play that key. {count} notes per round.",
  },
  "notes.level.L1": "C position",
  "notes.level.L2": "All notes on the staves",
  "notes.level.L3": "Ledger lines",
  "notes.level.L4": "Sharps and flats",
  "notes.levelOption": "Level {n}: {title}",
  "notes.levelLabel": "Level",
  "notes.start": { one: "Start {count} note", other: "Start {count} notes" },
  "notes.playThis": "Play this note",
  "notes.progress": "Note {i} of {n}",
  "notes.right": "Right: {name}",
  "notes.thisIs": "This is {name}",
  "notes.wrong": "You played {played} (red). The yellow key is {name}.",
  "notes.done": "Round done",
  "notes.saving": "Saving…",
  "notes.saved": "Saved.",
  "notes.notSaved": "This round was not saved: {error}. Is server.py running?",
  "notes.again": "Start again",
  "notes.score": "{right} of {cards} right ({percent}).",
  "notes.time": "Typical answer time: {seconds} s.",
  "notes.weakest": "Practice these next: {notes}.",

  // Songs
  "songs.hands.R": "Right hand",
  "songs.hands.L": "Left hand",
  "songs.hands.RL": "Both hands",
  "songs.handsLabel": "Hands",
  "songs.import": "Import a song",
  "songs.importHelp": "Import sheet music as MusicXML (.mxl, .musicxml) or a MIDI file (.mid). "
    + "On musescore.com, select Download, then MusicXML.",
  "songs.dropHint": "You can also drop a file on this window.",
  "songs.contents": "Contents",
  "songs.listFailed": "The song list did not load: {error}. Is server.py running?",
  "songs.empty": "No songs yet. Import a MusicXML or MIDI file.",
  "songs.measures": { one: "{count} measure", other: "{count} measures" },
  "songs.stopFirst": "Stop first, then import the file.",
  "songs.importing": "Importing {file}…",
  "songs.notImported": "{file} was not imported. {error}",
  "songs.opening": "Opening the song…",
  "songs.openFailed": "The song did not open: {error}",
  "songs.drawing": "Drawing the sheet music…",
  "songs.drawFailed": "The sheet music could not be drawn ({error}). Practice and Listen still work.",
  "songs.allSongs": "All songs",
  "songs.firstMeasure": "First measure",
  "songs.lastMeasure": "Last measure",
  "songs.measuresLabel": "Measures",
  "songs.to": "to",
  "songs.showKeys": "Show keys",
  "songs.repeat": "Repeat",
  "songs.practice": "Practice",
  "songs.listen": "Listen",
  "songs.stop": "Stop",
  "songs.tempoLabel": "Listen tempo",
  "songs.tempoOption": "{percent} · {bpm} BPM",
  "songs.noNotes.R": "The right hand has no notes in measures {from} to {to}.",
  "songs.noNotes.L": "The left hand has no notes in measures {from} to {to}.",
  "songs.noNotes.RL": "Both hands have no notes in measures {from} to {to}.",
  "songs.steps": { one: "{count} step", other: "{count} steps" },
  "songs.ready": "{hands}, measures {from} to {to}: {steps}. "
    + "Practice waits for each note. Listen plays the music on your keyboard.",
  "songs.playNote": "Play the highlighted note. Measure {m} · step {i} of {n}",
  "songs.playNotes": "Play the highlighted notes. Measure {m} · step {i} of {n}",
  "songs.notNote": "Not {name}. Look at the highlighted note again.",
  "songs.notNotes": "Not {name}. Look at the highlighted notes again.",
  "songs.tooFew": "Stopped. Too few steps to save.",
  "songs.doneSaving": "Done. Saving…",
  "songs.stoppedSaving": "Stopped. Saving what you played…",
  "songs.notSaved": "Not saved: {error}. Is server.py running?",
  "songs.doneSaved": "Done. Saved.",
  "songs.stoppedSaved": "Stopped. Saved.",
  "songs.result": {
    one: "{clean} of {count} step right the first time ({percent}).",
    other: "{clean} of {count} steps right the first time ({percent}).",
  },
  "songs.time": "Typical time per step: {seconds} s.",
  "songs.mostMistakes": "Most mistakes: measure {measures}.",
  "songs.slowest": "Slowest: measure {measure} ({notes}), {seconds} s.",
  "songs.next.measure": "Next: practice measure {m} alone. Set Measures to {m} to {m} and turn on Repeat.",
  "songs.next.again": "Next: the same again. Aim for {percent} right the first time.",
  "songs.next.left": "Next: the left hand alone, then both hands.",
  "songs.next.both": "Next: both hands.",
  "songs.next.record": "Next: play it from the start without stops, and say \"record\" in the chat for feedback on your timing.",
  "songs.connectFirst": "Listen plays the song on your keyboard. Connect the keyboard first.",
  "songs.listening": "Listening at {percent}. Measure {m}",
  "songs.listenDone": "Done. Listen again, or press Practice.",
  "songs.stopped": "Stopped.",
};

const nl = {
  "nav.label": "Oefenvorm",
  "mode.explore": "Verkennen",
  "mode.notes": "Notenlezen",
  "mode.songs": "Liedjes",
  "lang.label": "Taal",
  "page.label": "Muziek",
  "staff.label": "Notenbalken met viool- en bassleutel",
  "keyboard.label": "Klavier",
  "status.starting": "Zoeken naar je keyboard…",
  "status.ok": "{name} is verbonden",
  "status.none": "Geen keyboard gevonden. Controleer de USB-kabel en of het keyboard aanstaat.",
  "status.denied": "MIDI is geblokkeerd voor deze pagina. Sta MIDI-apparaten toe in de site-instellingen "
    + "(het pictogram links van het adres) en laad de pagina opnieuw.",
  "status.unsupported": "Deze browser heeft geen Web MIDI. Open deze pagina in Chrome.",
  "error.server": "de server antwoordde {status}",
  "error.noScore": "geen bladmuziek voor dit liedje ({status})",

  "clef.treble": "vioolsleutel",
  "clef.bass": "bassleutel",
  "ordinal": "{n}e",
  "place.line": "lijn {n} in de {clef}",
  "place.space": "tussenruimte {n} in de {clef}",
  "place.justAbove": "net boven de notenbalk ({clef})",
  "place.justBelow": "net onder de notenbalk ({clef})",
  "place.onLedgerAbove": "op de {ordinal} hulplijn boven de notenbalk ({clef})",
  "place.onLedgerBelow": "op de {ordinal} hulplijn onder de notenbalk ({clef})",
  "place.beyondLedgerAbove": "boven de {ordinal} hulplijn boven de notenbalk ({clef})",
  "place.beyondLedgerBelow": "onder de {ordinal} hulplijn onder de notenbalk ({clef})",
  "note.middleC": "De centrale C.",
  "note.blackKey": "Zwarte toets. Heet ook {name}.",
  "note.lines": "De lijnen in de {clef}, van onder naar boven: {letters}.",
  "note.spaces": "De tussenruimtes in de {clef}, van onder naar boven: {letters}.",
  "interval.0": "prime",
  "interval.1": "kleine secunde",
  "interval.2": "grote secunde",
  "interval.3": "kleine terts",
  "interval.4": "grote terts",
  "interval.5": "reine kwart",
  "interval.6": "tritonus",
  "interval.7": "reine kwint",
  "interval.8": "kleine sext",
  "interval.9": "grote sext",
  "interval.10": "kleine septiem",
  "interval.11": "grote septiem",
  "interval.12": "octaaf",
  "halfSteps": { one: "{count} halve toon", other: "{count} halve tonen" },
  "octaves": { one: "{count} octaaf", other: "{count} octaven" },
  "interval.count": "{interval} ({steps})",
  "interval.octaves": "{octaves} ({steps})",
  "interval.plus": "{interval} plus {octaves} ({steps})",

  "explore.prompt": "Speel een toets",
  "explore.help": "Hier zie je de naam en de plaats op de notenbalk.",
  "explore.interval": "Interval: {name}.",
  "explore.chord": {
    one: "{count} toets. Akkoordnamen komen in een latere stap.",
    other: "{count} toetsen. Akkoordnamen komen in een latere stap.",
  },

  "notes.help": {
    one: "Er verschijnt een noot op de notenbalk. Speel die toets. {count} noot per ronde.",
    other: "Er verschijnt een noot op de notenbalk. Speel die toets. {count} noten per ronde.",
  },
  "notes.level.L1": "C-positie",
  "notes.level.L2": "Alle noten op de notenbalken",
  "notes.level.L3": "Hulplijnen",
  "notes.level.L4": "Kruisen en mollen",
  "notes.levelOption": "Niveau {n}: {title}",
  "notes.levelLabel": "Niveau",
  "notes.start": { one: "Start {count} noot", other: "Start {count} noten" },
  "notes.playThis": "Speel deze noot",
  "notes.progress": "Noot {i} van {n}",
  "notes.right": "Goed: {name}",
  "notes.thisIs": "Dit is {name}",
  "notes.wrong": "Je speelde {played} (rood). De gele toets is {name}.",
  "notes.done": "Ronde klaar",
  "notes.saving": "Opslaan…",
  "notes.saved": "Opgeslagen.",
  "notes.notSaved": "Deze ronde is niet opgeslagen: {error}. Draait server.py?",
  "notes.again": "Opnieuw",
  "notes.score": "{right} van {cards} goed ({percent}).",
  "notes.time": "Typische antwoordtijd: {seconds} s.",
  "notes.weakest": "Oefen deze hierna: {notes}.",

  "songs.hands.R": "Rechterhand",
  "songs.hands.L": "Linkerhand",
  "songs.hands.RL": "Beide handen",
  "songs.handsLabel": "Handen",
  "songs.import": "Liedje importeren",
  "songs.importHelp": "Importeer bladmuziek als MusicXML (.mxl, .musicxml) of een MIDI-bestand (.mid). "
    + "Kies op musescore.com Download en dan MusicXML.",
  "songs.dropHint": "Je kunt een bestand ook naar dit venster slepen.",
  "songs.contents": "Inhoud",
  "songs.listFailed": "De lijst met liedjes is niet geladen: {error}. Draait server.py?",
  "songs.empty": "Nog geen liedjes. Importeer een MusicXML- of MIDI-bestand.",
  "songs.measures": { one: "{count} maat", other: "{count} maten" },
  "songs.stopFirst": "Stop eerst, en importeer dan het bestand.",
  "songs.importing": "{file} importeren…",
  "songs.notImported": "{file} is niet geïmporteerd. {error}",
  "songs.opening": "Liedje openen…",
  "songs.openFailed": "Het liedje is niet geopend: {error}",
  "songs.drawing": "Bladmuziek tekenen…",
  "songs.drawFailed": "De bladmuziek kon niet worden getekend ({error}). Oefenen en Luisteren werken nog wel.",
  "songs.allSongs": "Alle liedjes",
  "songs.firstMeasure": "Eerste maat",
  "songs.lastMeasure": "Laatste maat",
  "songs.measuresLabel": "Maten",
  "songs.to": "tot",
  "songs.showKeys": "Toetsen tonen",
  "songs.repeat": "Herhalen",
  "songs.practice": "Oefenen",
  "songs.listen": "Luisteren",
  "songs.stop": "Stop",
  "songs.tempoLabel": "Tempo bij Luisteren",
  "songs.tempoOption": "{percent} · {bpm} BPM",
  "songs.noNotes.R": "De rechterhand heeft geen noten in maat {from} tot {to}.",
  "songs.noNotes.L": "De linkerhand heeft geen noten in maat {from} tot {to}.",
  "songs.noNotes.RL": "Beide handen hebben geen noten in maat {from} tot {to}.",
  "songs.steps": { one: "{count} stap", other: "{count} stappen" },
  "songs.ready": "{hands}, maat {from} tot {to}: {steps}. "
    + "Bij Oefenen wacht de app op elke noot. Bij Luisteren speelt je keyboard de muziek.",
  "songs.playNote": "Speel de gemarkeerde noot. Maat {m} · stap {i} van {n}",
  "songs.playNotes": "Speel de gemarkeerde noten. Maat {m} · stap {i} van {n}",
  "songs.notNote": "Niet {name}. Kijk nog eens naar de gemarkeerde noot.",
  "songs.notNotes": "Niet {name}. Kijk nog eens naar de gemarkeerde noten.",
  "songs.tooFew": "Gestopt. Te weinig stappen om op te slaan.",
  "songs.doneSaving": "Klaar. Opslaan…",
  "songs.stoppedSaving": "Gestopt. Wat je speelde wordt opgeslagen…",
  "songs.notSaved": "Niet opgeslagen: {error}. Draait server.py?",
  "songs.doneSaved": "Klaar. Opgeslagen.",
  "songs.stoppedSaved": "Gestopt. Opgeslagen.",
  "songs.result": {
    one: "{clean} van {count} stap de eerste keer goed ({percent}).",
    other: "{clean} van {count} stappen de eerste keer goed ({percent}).",
  },
  "songs.time": "Typische tijd per stap: {seconds} s.",
  "songs.mostMistakes": "De meeste fouten: maat {measures}.",
  "songs.slowest": "Het langzaamst: maat {measure} ({notes}), {seconds} s.",
  "songs.next.measure": "Hierna: oefen maat {m} apart. Zet Maten op {m} tot {m} en zet Herhalen aan.",
  "songs.next.again": "Hierna: nog een keer hetzelfde. Probeer {percent} de eerste keer goed te spelen.",
  "songs.next.left": "Hierna: de linkerhand apart, dan beide handen.",
  "songs.next.both": "Hierna: beide handen.",
  "songs.next.record": "Hierna: speel het van begin tot eind zonder te stoppen, en vraag in de chat om een opname "
    + "voor feedback op je timing.",
  "songs.connectFirst": "Bij Luisteren speelt je keyboard het liedje. Sluit eerst het keyboard aan.",
  "songs.listening": "Luisteren op {percent}. Maat {m}",
  "songs.listenDone": "Klaar. Luister nog eens, of kies Oefenen.",
  "songs.stopped": "Gestopt.",
};

const ro = {
  "nav.label": "Mod de exersare",
  "mode.explore": "Explorează",
  "mode.notes": "Citirea notelor",
  "mode.songs": "Cântece",
  "lang.label": "Limbă",
  "page.label": "Muzică",
  "staff.label": "Portativ dublu, cu cheia sol și cheia fa",
  "keyboard.label": "Claviatură",
  "status.starting": "Caut orga…",
  "status.ok": "Conectat: {name}",
  "status.none": "Nu am găsit nicio orgă. Verifică cablul USB și dacă orga este pornită.",
  "status.denied": "MIDI este blocat pentru această pagină. Permite dispozitivele MIDI în setările site-ului "
    + "(pictograma din stânga adresei), apoi reîncarcă pagina.",
  "status.unsupported": "Acest browser nu are Web MIDI. Deschide pagina în Chrome.",
  "error.server": "serverul a răspuns {status}",
  "error.noScore": "nu există partitură pentru acest cântec ({status})",

  "clef.treble": "cheia sol",
  "clef.bass": "cheia fa",
  "ordinal": "{n}",
  "place.line": "pe linia {n} ({clef})",
  "place.space": "în spațiul {n} ({clef})",
  "place.justAbove": "imediat deasupra portativului ({clef})",
  "place.justBelow": "imediat sub portativ ({clef})",
  "place.onLedgerAbove": "pe linia suplimentară {ordinal} deasupra portativului ({clef})",
  "place.onLedgerBelow": "pe linia suplimentară {ordinal} sub portativ ({clef})",
  "place.beyondLedgerAbove": "deasupra liniei suplimentare {ordinal} de deasupra portativului ({clef})",
  "place.beyondLedgerBelow": "sub linia suplimentară {ordinal} de sub portativ ({clef})",
  "note.middleC": "C central.",
  "note.blackKey": "Clapă neagră. Se mai numește {name}.",
  "note.lines": "Liniile în {clef}, de jos în sus: {letters}.",
  "note.spaces": "Spațiile în {clef}, de jos în sus: {letters}.",
  "interval.0": "primă",
  "interval.1": "secundă mică",
  "interval.2": "secundă mare",
  "interval.3": "terță mică",
  "interval.4": "terță mare",
  "interval.5": "cvartă perfectă",
  "interval.6": "triton",
  "interval.7": "cvintă perfectă",
  "interval.8": "sextă mică",
  "interval.9": "sextă mare",
  "interval.10": "septimă mică",
  "interval.11": "septimă mare",
  "interval.12": "octavă",
  "halfSteps": { one: "{count} semiton", few: "{count} semitonuri", other: "{count} de semitonuri" },
  "octaves": { one: "{count} octavă", few: "{count} octave", other: "{count} de octave" },
  "interval.count": "{interval} ({steps})",
  "interval.octaves": "{octaves} ({steps})",
  "interval.plus": "{interval} plus {octaves} ({steps})",

  "explore.prompt": "Apasă o clapă",
  "explore.help": "Aici apar numele notei și locul ei pe portativ.",
  "explore.interval": "Interval: {name}.",
  "explore.chord": {
    one: "{count} clapă. Numele acordurilor vin într-un pas următor.",
    few: "{count} clape. Numele acordurilor vin într-un pas următor.",
    other: "{count} de clape. Numele acordurilor vin într-un pas următor.",
  },

  "notes.help": {
    one: "Pe portativ apare o notă. Apasă clapa ei. {count} notă pe rundă.",
    few: "Pe portativ apare o notă. Apasă clapa ei. {count} note pe rundă.",
    other: "Pe portativ apare o notă. Apasă clapa ei. {count} de note pe rundă.",
  },
  "notes.level.L1": "Poziția C",
  "notes.level.L2": "Toate notele de pe portative",
  "notes.level.L3": "Linii suplimentare",
  "notes.level.L4": "Diezi și bemoli",
  "notes.levelOption": "Nivelul {n}: {title}",
  "notes.levelLabel": "Nivel",
  "notes.start": {
    one: "Începe runda ({count} notă)",
    few: "Începe runda ({count} note)",
    other: "Începe runda ({count} de note)",
  },
  "notes.playThis": "Cântă această notă",
  "notes.progress": "Nota {i} din {n}",
  "notes.right": "Corect: {name}",
  "notes.thisIs": "Aceasta este {name}",
  "notes.wrong": "Ai apăsat {played} (roșu). Clapa galbenă este {name}.",
  "notes.done": "Runda s-a terminat",
  "notes.saving": "Se salvează…",
  "notes.saved": "Salvat.",
  "notes.notSaved": "Runda nu a fost salvată: {error}. Rulează server.py?",
  "notes.again": "Începe din nou",
  "notes.score": "{right} din {cards} corecte ({percent}).",
  "notes.time": "Timp obișnuit de răspuns: {seconds} s.",
  "notes.weakest": "Exersează în continuare: {notes}.",

  "songs.hands.R": "Mâna dreaptă",
  "songs.hands.L": "Mâna stângă",
  "songs.hands.RL": "Ambele mâini",
  "songs.handsLabel": "Mâini",
  "songs.import": "Importă un cântec",
  "songs.importHelp": "Importă partituri în format MusicXML (.mxl, .musicxml) sau un fișier MIDI (.mid). "
    + "Pe musescore.com, alege Download, apoi MusicXML.",
  "songs.dropHint": "Poți și să tragi un fișier în această fereastră.",
  "songs.contents": "Cuprins",
  "songs.listFailed": "Lista de cântece nu s-a încărcat: {error}. Rulează server.py?",
  "songs.empty": "Încă nu ai cântece. Importă un fișier MusicXML sau MIDI.",
  "songs.measures": { one: "{count} măsură", few: "{count} măsuri", other: "{count} de măsuri" },
  "songs.stopFirst": "Oprește mai întâi, apoi importă fișierul.",
  "songs.importing": "Se importă {file}…",
  "songs.notImported": "{file} nu a fost importat. {error}",
  "songs.opening": "Se deschide cântecul…",
  "songs.openFailed": "Cântecul nu s-a deschis: {error}",
  "songs.drawing": "Se desenează partitura…",
  "songs.drawFailed": "Partitura nu a putut fi desenată ({error}). Exersează și Ascultă funcționează în continuare.",
  "songs.allSongs": "Toate cântecele",
  "songs.firstMeasure": "Prima măsură",
  "songs.lastMeasure": "Ultima măsură",
  "songs.measuresLabel": "Măsurile",
  "songs.to": "până la",
  "songs.showKeys": "Arată clapele",
  "songs.repeat": "Repetă",
  "songs.practice": "Exersează",
  "songs.listen": "Ascultă",
  "songs.stop": "Oprește",
  "songs.tempoLabel": "Tempo pentru Ascultă",
  "songs.tempoOption": "{percent} · {bpm} BPM",
  "songs.noNotes.R": "Mâna dreaptă nu are note în măsurile {from}–{to}.",
  "songs.noNotes.L": "Mâna stângă nu are note în măsurile {from}–{to}.",
  "songs.noNotes.RL": "Nicio mână nu are note în măsurile {from}–{to}.",
  "songs.steps": { one: "{count} pas", few: "{count} pași", other: "{count} de pași" },
  "songs.ready": "{hands}, măsurile {from}–{to}: {steps}. "
    + "La Exersează, aplicația așteaptă fiecare notă. La Ascultă, orga cântă muzica.",
  "songs.playNote": "Cântă nota evidențiată. Măsura {m} · pasul {i} din {n}",
  "songs.playNotes": "Cântă notele evidențiate. Măsura {m} · pasul {i} din {n}",
  "songs.notNote": "Nu {name}. Uită-te din nou la nota evidențiată.",
  "songs.notNotes": "Nu {name}. Uită-te din nou la notele evidențiate.",
  "songs.tooFew": "Oprit. Prea puțini pași pentru a salva.",
  "songs.doneSaving": "Gata. Se salvează…",
  "songs.stoppedSaving": "Oprit. Se salvează ce ai cântat…",
  "songs.notSaved": "Nesalvat: {error}. Rulează server.py?",
  "songs.doneSaved": "Gata. Salvat.",
  "songs.stoppedSaved": "Oprit. Salvat.",
  "songs.result": {
    one: "{clean} din {count} pas corect de prima dată ({percent}).",
    few: "{clean} din {count} pași corecți de prima dată ({percent}).",
    other: "{clean} din {count} de pași corecți de prima dată ({percent}).",
  },
  "songs.time": "Timp obișnuit pe pas: {seconds} s.",
  "songs.mostMistakes": "Cele mai multe greșeli: măsura {measures}.",
  "songs.slowest": "Cel mai încet: măsura {measure} ({notes}), {seconds} s.",
  "songs.next.measure": "Pasul următor: exersează doar măsura {m}. Pune Măsurile pe {m} până la {m} și bifează Repetă.",
  "songs.next.again": "Pasul următor: același lucru încă o dată. Țintește {percent} corect de prima dată.",
  "songs.next.left": "Pasul următor: mâna stângă singură, apoi ambele mâini.",
  "songs.next.both": "Pasul următor: ambele mâini.",
  "songs.next.record": "Pasul următor: cântă de la început fără opriri și cere în chat o înregistrare, "
    + "pentru feedback despre ritm.",
  "songs.connectFirst": "La Ascultă, orga cântă melodia. Conectează mai întâi orga.",
  "songs.listening": "Ascultare la {percent}. Măsura {m}",
  "songs.listenDone": "Gata. Ascultă din nou sau apasă Exersează.",
  "songs.stopped": "Oprit.",
};

export const MESSAGES = { en, nl, ro };

const changes = new EventTarget();
const pluralRules = {};
let language = firstLanguage();

/** The saved choice, else the first browser language that the app has, else English. */
function firstLanguage() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved in LANGUAGES) return saved;
  } catch { /* storage is optional */ }
  for (const tag of navigator.languages ?? [navigator.language]) {
    const code = String(tag).slice(0, 2).toLowerCase();
    if (code in LANGUAGES) return code;
  }
  return "en";
}

export function getLanguage() {
  return language;
}

/** Change the language. save: false keeps the stored choice (test pages use it). */
export function setLanguage(code, { save = true } = {}) {
  if (!(code in LANGUAGES)) throw new Error(`unknown language: ${code}`);
  if (save) {
    try { localStorage.setItem(STORAGE_KEY, code); } catch { /* storage is optional */ }
  }
  if (code === language) return;
  language = code;
  document.documentElement.lang = code;
  changes.dispatchEvent(new Event("change"));
}

export function onLanguageChange(listener, options) {
  changes.addEventListener("change", listener, options);
}

/** The text for key in the current language, with {values} filled in. */
export function t(key, values = {}) {
  let message = MESSAGES[language][key] ?? MESSAGES.en[key];
  if (message === undefined) return key;
  if (typeof message === "function") return message(values);
  if (typeof message === "object") {
    pluralRules[language] ??= new Intl.PluralRules(language);
    message = message[pluralRules[language].select(values.count)] ?? message.other;
  }
  return message.replace(/\{(\w+)\}/g, (hole, name) => (name in values ? String(values[name]) : hole));
}

/** 1250 ms -> "1.3" (English) or "1,3" (Dutch, Romanian). */
export function formatSeconds(ms) {
  return new Intl.NumberFormat(language, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(ms / 1000);
}

/** 0.95 -> "95%" (English, Dutch) or "95 %" (Romanian). */
export function formatPercent(ratio) {
  return new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 0 }).format(ratio);
}

/** The fixed text of the page: data-i18n="key" sets the text, data-i18n-aria-label="key" the label. */
export function translatePage(root = document) {
  document.documentElement.lang = language;
  for (const node of root.querySelectorAll("[data-i18n]")) node.textContent = t(node.dataset.i18n);
  for (const node of root.querySelectorAll("[data-i18n-aria-label]")) {
    node.setAttribute("aria-label", t(node.dataset.i18nAriaLabel));
  }
}
