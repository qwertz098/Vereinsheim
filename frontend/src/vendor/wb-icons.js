/*
 * wb-icons: the shared icon set of the Werkbank suite (convention "Icons", README section 5).
 * One file, no framework, no build. Drawings on a 24 x 24 grid: an outline in currentColor over an optional tone
 * (class t-blue ... names the tool group's colour). How they look comes from wb-icons.css and the attribute
 * data-icons on any ancestor (fine, accent, grey, colour, solid).
 *
 *   wbIcon("save")                       -> '<svg class="wb-ico h-blue" ...>...</svg>'
 *   wbIcon.names                         -> all names
 *   wbIcon.style("auto", "werkbank-light") -> "fine"   (the style to put in data-icons)
 *
 * Origin: PlanQ apps/desktop/src/icons.ts (2026-11-17). Change drawings here first, then copy the file into the projects.
 */
(function () {
  const ICONS = {
    translate: "<rect class=\"t-teal\" x=\"3\" y=\"4\" width=\"11\" height=\"9\" rx=\"1.5\"/><path d=\"M4.5 4h8A1.5 1.5 0 0 1 14 5.5v6a1.5 1.5 0 0 1-1.5 1.5H8l-3 2.5V13h-.5A1.5 1.5 0 0 1 3 11.5v-6A1.5 1.5 0 0 1 4.5 4z\"/><path d=\"M6.5 11 8.5 6l2 5M7.2 9.5h2.6\"/><path d=\"M14 9h5.5A1.5 1.5 0 0 1 21 10.5v6a1.5 1.5 0 0 1-1.5 1.5H19v2.5L16 18h-4.5A1.5 1.5 0 0 1 10 16.5V15\"/><path d=\"M13.5 12.5h5M16 11.5v1M14.5 16c2-1 3-2.5 3.5-3.5M15 13.5c.8 1.3 1.8 2.2 3 2.7\"/>",
    home: "<path class=\"t-blue\" d=\"M5.5 10v10h13V10L12 4.5z\"/><path d=\"M3 11.5 12 4l9 7.5\"/><path d=\"M5.5 10v10h5v-6h3v6h5V10\"/>",
    sheets: "<rect class=\"t-blue\" x=\"7.5\" y=\"3\" width=\"13\" height=\"15.5\" rx=\"1.5\"/><rect x=\"7.5\" y=\"3\" width=\"13\" height=\"15.5\" rx=\"1.5\"/><path d=\"M4 7v12.5A1.5 1.5 0 0 0 5.5 21H16M10.5 8h7M10.5 11.5h7M10.5 15h4\"/>",
    sheet: "<rect class=\"t-blue\" x=\"4.5\" y=\"3\" width=\"15\" height=\"18\" rx=\"1.5\"/><rect x=\"4.5\" y=\"3\" width=\"15\" height=\"18\" rx=\"1.5\"/><path d=\"M8 8h3.5v5H16\"/><circle cx=\"16\" cy=\"8\" r=\"1.5\"/><path d=\"M8 17h8\"/>",
    cube: "<path class=\"t-teal\" d=\"M12 3 20 7.5v9L12 21l-8-4.5v-9z\"/><path d=\"M12 3 20 7.5v9L12 21l-8-4.5v-9z\"/><path d=\"M4 7.5 12 12l8-4.5M12 12v9\"/>",
    star: "<path class=\"t-orange\" d=\"M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z\"/><path d=\"M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z\"/>",
    scan: "<rect class=\"t-blue\" x=\"4\" y=\"4\" width=\"6\" height=\"6\" rx=\"1\"/><rect x=\"4\" y=\"4\" width=\"6\" height=\"6\" rx=\"1\"/><rect x=\"14\" y=\"4\" width=\"6\" height=\"6\" rx=\"1\"/><rect x=\"4\" y=\"14\" width=\"6\" height=\"6\" rx=\"1\"/><path d=\"M14 14h2.5v2.5H14zM19.5 19.5h.5M14 20h2.5M20 14v2.5\"/>",
    open: "<path class=\"t-orange\" d=\"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z\"/><path d=\"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z\"/><path d=\"M3 10h18\"/>",
    comment: "<path class=\"t-orange\" d=\"M4 4h16v12H10l-5 4.5V16H4z\"/><path d=\"M4 4h16v12H10l-5 4.5V16H4z\"/><path d=\"M12 7v4.5\"/><path d=\"M12 13.8h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/>",
    photo: "<path class=\"t-blue\" d=\"M3 9.5A2.5 2.5 0 0 1 5.5 7h2l1.5-2h6l1.5 2h2A2.5 2.5 0 0 1 21 9.5v7A2.5 2.5 0 0 1 18.5 19h-13A2.5 2.5 0 0 1 3 16.5z\"/><path d=\"M3 9.5A2.5 2.5 0 0 1 5.5 7h2l1.5-2h6l1.5 2h2A2.5 2.5 0 0 1 21 9.5v7A2.5 2.5 0 0 1 18.5 19h-13A2.5 2.5 0 0 1 3 16.5z\"/><circle cx=\"12\" cy=\"13\" r=\"3.5\"/>",
    attach: "<path class=\"t-blue\" d=\"M15.5 6.5 8 14a2.1 2.1 0 0 0 3 3l7.5-7.5a3.9 3.9 0 0 0-5.5-5.5L5.5 11.5a5.7 5.7 0 0 0 8 8l6-6\" fill=\"none\" stroke-width=\"3\" opacity=\".35\"/><path d=\"M15.5 6.5 8 14a2.1 2.1 0 0 0 3 3l7.5-7.5a3.9 3.9 0 0 0-5.5-5.5L5.5 11.5a5.7 5.7 0 0 0 8 8l6-6\"/>",
    mic: "<rect class=\"t-red\" x=\"9\" y=\"3\" width=\"6\" height=\"11\" rx=\"3\"/><rect x=\"9\" y=\"3\" width=\"6\" height=\"11\" rx=\"3\"/><path d=\"M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7\"/>",
    record: "<circle class=\"t-red\" cx=\"12\" cy=\"12\" r=\"6\"/><circle cx=\"12\" cy=\"12\" r=\"8.5\"/><circle cx=\"12\" cy=\"12\" r=\"4.5\"/>",
    note: "<path class=\"t-orange\" d=\"M5 4h14v10l-6 6H5z\"/><path d=\"M5 4h14v10l-6 6H5z\"/><path d=\"M13 20v-6h6M8 8.5h8M8 12h5\"/>",
    protocol: "<rect class=\"t-green\" x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><path d=\"M7.8 8.5 9 9.7l2.3-2.4M7.8 14.5 9 15.7l2.3-2.4M13.5 8.5H17M13.5 14.5H17\"/>",
    pen: "<path class=\"t-red\" d=\"M15 4.5l4.5 4.5L9 19.5 4 20l.5-5z\"/><path d=\"M15 4.5l4.5 4.5L9 19.5 4 20l.5-5z\"/><path d=\"M13 6.5l4.5 4.5\"/>",
    eye: "<circle class=\"t-blue\" cx=\"12\" cy=\"12\" r=\"3.2\"/><path d=\"M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z\"/><circle cx=\"12\" cy=\"12\" r=\"3.2\"/>",
    info: "<circle class=\"t-blue\" cx=\"12\" cy=\"12\" r=\"9\"/><circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 11v6\"/><path d=\"M12 7.8h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/>",
    undo: "<path d=\"M9 6 5 10l4 4\"/><path d=\"M5 10h9.5a5 5 0 0 1 0 10H12\"/>",
    redo: "<path d=\"M15 6l4 4-4 4\"/><path d=\"M19 10H9.5a5 5 0 0 0 0 10H12\"/>",
    fit: "<rect class=\"t-blue\" x=\"8\" y=\"8\" width=\"8\" height=\"8\" rx=\"1.5\"/><path d=\"M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5\"/><rect x=\"8\" y=\"8\" width=\"8\" height=\"8\" rx=\"1.5\"/>",
    menu: "<path d=\"M4 6.5h16M4 12h16M4 17.5h16\"/>",
    help: "<circle class=\"t-blue\" cx=\"12\" cy=\"12\" r=\"9\"/><circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M9.5 9.6a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1.9-1.1 1.6v.6\"/><path d=\"M12 17.2h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/>",
    settings: "<circle class=\"t-knob\" cx=\"9\" cy=\"7\" r=\"2.1\"/><circle class=\"t-knob\" cx=\"15.5\" cy=\"12\" r=\"2.1\"/><circle class=\"t-knob\" cx=\"7\" cy=\"17\" r=\"2.1\"/><path d=\"M4 7h2.9M11.1 7H20M4 12h9.4M17.6 12H20M4 17h.9M9.1 17H20\"/><circle cx=\"9\" cy=\"7\" r=\"2.1\"/><circle cx=\"15.5\" cy=\"12\" r=\"2.1\"/><circle cx=\"7\" cy=\"17\" r=\"2.1\"/>",
    pdf: "<path class=\"t-violet\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4M8.8 13h6.4M8.8 16.5h4.4\"/>",
    cloudDown: "<path class=\"t-blue\" d=\"M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z\"/><path d=\"M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5H16\"/><path d=\"M12 11v9M8.8 17 12 20.2 15.2 17\"/>",
    cloudDone: "<path class=\"t-blue\" d=\"M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z\"/><path d=\"M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z\"/><path d=\"M9.5 13.5l2 2 3.5-3.5\"/>",
    cloudUp: "<path class=\"t-blue\" d=\"M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z\"/><path d=\"M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5H16\"/><path d=\"M8 18h1\"/><path d=\"M12 20v-8.5M8.8 14.7 12 11.5l3.2 3.2\"/>",
    cloudOff: "<path d=\"M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z\"/><path d=\"M3 3l18 18\"/>",
    save: "<path class=\"t-blue\" d=\"M5 4h11l3 3v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1z\"/><path d=\"M5 4h11l3 3v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1z\"/><path d=\"M8 4v5h7V4\"/><rect x=\"8\" y=\"13\" width=\"8\" height=\"7\"/>",
    new: "<path class=\"t-blue\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4M12 11v6M9 14h6\"/>",
    example: "<path class=\"t-orange\" d=\"M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z\"/><path d=\"M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z\"/>",
    navTree: "<rect class=\"t-blue\" x=\"3\" y=\"3\" width=\"7\" height=\"5\" rx=\"1.2\"/><rect x=\"3\" y=\"3\" width=\"7\" height=\"5\" rx=\"1.2\"/><rect x=\"14\" y=\"10\" width=\"7\" height=\"4.5\" rx=\"1.2\"/><rect x=\"14\" y=\"16.5\" width=\"7\" height=\"4.5\" rx=\"1.2\"/><path d=\"M6.5 8v10.8h7.5M6.5 12.2h7.5\"/>",
    navRevisions: "<circle class=\"t-violet\" cx=\"12.5\" cy=\"12\" r=\"7.5\"/><path d=\"M4.5 12a8 8 0 1 0 2.4-5.7\"/><path d=\"M4.2 3.8v3.6h3.6\"/><path d=\"M12.5 8v4.3l3 1.8\"/>",
    retrofit: "<circle class=\"t-orange\" cx=\"17\" cy=\"17\" r=\"4.5\"/><path d=\"M14.5 4.2a4.3 4.3 0 0 0-5.6 5.6L3.4 15.3a1.6 1.6 0 0 0 2.3 2.3l5.5-5.5a4.3 4.3 0 0 0 5.6-5.6l-2.4 2.4-2.2-.5-.5-2.2zM17 14.5v5M14.5 17h5\"/>",
    move: "<circle class=\"t-blue\" cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"M12 3v18M3 12h18M12 3l-2.5 2.5M12 3l2.5 2.5M12 21l-2.5-2.5M12 21l2.5-2.5M3 12l2.5-2.5M3 12l2.5 2.5M21 12l-2.5-2.5M21 12l-2.5 2.5\"/>",
    navDevices: "<rect class=\"t-teal\" x=\"6\" y=\"6\" width=\"12\" height=\"12\" rx=\"2\"/><rect x=\"6\" y=\"6\" width=\"12\" height=\"12\" rx=\"2\"/><path d=\"M9.5 2.8V6M14.5 2.8V6M9.5 18v3.2M14.5 18v3.2M2.8 9.5H6M2.8 14.5H6M18 9.5h3.2M18 14.5h3.2\"/>",
    navTerminals: "<rect class=\"t-blue\" x=\"5\" y=\"3\" width=\"3.5\" height=\"18\"/><rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\".5\"/><path d=\"M8.5 3v18M12 3v18M15.5 3v18\"/><circle cx=\"6.75\" cy=\"6.5\" r=\"1\"/><circle cx=\"6.75\" cy=\"17.5\" r=\"1\"/><circle cx=\"10.25\" cy=\"6.5\" r=\"1\"/><circle cx=\"10.25\" cy=\"17.5\" r=\"1\"/><circle cx=\"13.75\" cy=\"6.5\" r=\"1\"/><circle cx=\"13.75\" cy=\"17.5\" r=\"1\"/><circle cx=\"17.25\" cy=\"6.5\" r=\"1\"/><circle cx=\"17.25\" cy=\"17.5\" r=\"1\"/>",
    navCables: "<ellipse class=\"t-orange\" cx=\"12\" cy=\"12\" rx=\"8.2\" ry=\"3.2\"/><path d=\"M8 2.5v19M12 2.5v19M16 2.5v19\"/><ellipse cx=\"12\" cy=\"12\" rx=\"8.2\" ry=\"3.2\"/>",
    navConnections: "<circle class=\"t-orange\" cx=\"5\" cy=\"6\" r=\"2.3\"/><circle class=\"t-orange\" cx=\"19\" cy=\"18\" r=\"2.3\"/><circle cx=\"5\" cy=\"6\" r=\"2.3\"/><circle cx=\"19\" cy=\"18\" r=\"2.3\"/><path d=\"M7.3 6H11a2 2 0 0 1 2 2v8a2 2 0 0 0 2 2h1.7\"/>",
    wire: "<circle class=\"t-green\" cx=\"5\" cy=\"6\" r=\"2.3\"/><circle class=\"t-red\" cx=\"19\" cy=\"18\" r=\"2.3\"/><circle cx=\"5\" cy=\"6\" r=\"2.3\"/><circle cx=\"19\" cy=\"18\" r=\"2.3\"/><path d=\"M7.3 6H11a2 2 0 0 1 2 2v8a2 2 0 0 0 2 2h1.7\"/>",
    speaker: "<path class=\"t-blue\" d=\"M4 9.5h3.5L12 5.5v13l-4.5-4H4z\"/><path d=\"M4 9.5h3.5L12 5.5v13l-4.5-4H4z\"/><path d=\"M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11\"/>",
    navPlc: "<rect class=\"t-teal\" x=\"3\" y=\"4\" width=\"6\" height=\"16\"/><rect x=\"3\" y=\"4\" width=\"18\" height=\"16\" rx=\".5\"/><path d=\"M9 4v16M12 4v16M15 4v16M18 4v16\"/><rect x=\"4.5\" y=\"6.5\" width=\"3\" height=\"2.5\"/><path d=\"M10.5 7.5h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/><path d=\"M10.5 11v5.5\"/><path d=\"M13.5 7.5h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/><path d=\"M13.5 11v5.5\"/><path d=\"M16.5 7.5h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/><path d=\"M16.5 11v5.5\"/><path d=\"M19.5 7.5h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/><path d=\"M19.5 11v5.5\"/>",
    navNets: "<circle class=\"t-orange\" cx=\"12\" cy=\"7\" r=\"3\"/><circle cx=\"12\" cy=\"7\" r=\"3\"/><path d=\"M12 10v4.5M12 14.5l-6.5 6M12 14.5l6.5 6M12 14.5v6.5\"/>",
    navEx: "<path class=\"t-orange\" d=\"M12 2.8l8 4.6v9.2L12 21.2 4 16.6V7.4z\"/><path d=\"M12 2.8l8 4.6v9.2L12 21.2 4 16.6V7.4z\"/><path d=\"M10 9.5H7.5v5H10M7.5 12h2M12 9.5l4 5M16 9.5l-4 5\"/>",
    navSafety: "<path class=\"t-red\" d=\"M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z\"/><path d=\"M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z\"/><path d=\"M12 8v5\"/><path d=\"M12 16.2h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/>",
    navArticles: "<path class=\"t-violet\" d=\"M3 12.5V4a1 1 0 0 1 1-1h8.5l8.5 8.5-9 9z\"/><path d=\"M3 12.5V4a1 1 0 0 1 1-1h8.5l8.5 8.5-9 9z\"/><circle cx=\"7.5\" cy=\"7.5\" r=\"1.5\"/>",
    cutList: "<rect class=\"t-orange\" x=\"3\" y=\"14\" width=\"18\" height=\"6\" rx=\"1.5\"/><rect x=\"3\" y=\"14\" width=\"18\" height=\"6\" rx=\"1.5\"/><path d=\"M7 14v2.5M11 14v2.5M15 14v2.5M19 14v2.5\"/><path d=\"M12 3v8M9 8l3 3 3-3\"/>",
    ai: "<path class=\"t-violet\" d=\"M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 3.5V17h0A1.5 1.5 0 0 1 4 15.5z\"/><path d=\"M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 3.5V17A1.5 1.5 0 0 1 4 15.5z\"/><path d=\"M12 7.2l.9 2.2 2.2.9-2.2.9-.9 2.2-.9-2.2-2.2-.9 2.2-.9z\"/>",
    navBom: "<rect class=\"t-violet\" x=\"3\" y=\"3\" width=\"18\" height=\"18\" rx=\"2.5\"/><rect x=\"3\" y=\"3\" width=\"18\" height=\"18\" rx=\"2.5\"/><path d=\"M9.5 8h7.5M9.5 12h7.5M9.5 16h7.5\"/><path d=\"M6.5 8h.01M6.5 12h.01M6.5 16h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/>",
    navNotes: "<path class=\"t-orange\" d=\"M5 4h14v10l-6 6H5z\"/><path d=\"M5 4h14v10l-6 6H5z\"/><path d=\"M13 20v-6h6M8 8.5h8M8 12h5\"/>",
    navPathFns: "<rect class=\"t-blue\" x=\"3\" y=\"5\" width=\"18\" height=\"14\" rx=\"1.5\"/><rect x=\"3\" y=\"5\" width=\"18\" height=\"14\" rx=\"1.5\" stroke-dasharray=\"2 2\"/><path d=\"M7 10h10M7 14h6\"/>",
    navCheck: "<path class=\"t-green\" d=\"M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z\"/><path d=\"M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z\"/><path d=\"M8.7 12l2.4 2.4 4.3-4.6\"/>",
    navSymbols: "<rect class=\"t-teal\" x=\"4\" y=\"4\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect class=\"t-teal\" x=\"13\" y=\"13\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect x=\"4\" y=\"4\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect x=\"13\" y=\"4\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect x=\"4\" y=\"13\" width=\"7\" height=\"7\" rx=\"1.6\"/><rect x=\"13\" y=\"13\" width=\"7\" height=\"7\" rx=\"1.6\"/>",
    navDevlib: "<rect class=\"t-teal\" x=\"3.5\" y=\"7\" width=\"17\" height=\"13\" rx=\"1.5\"/><rect x=\"3.5\" y=\"7\" width=\"17\" height=\"13\" rx=\"1.5\" stroke-dasharray=\"3 2\"/><circle cx=\"9\" cy=\"10.3\" r=\"1.7\"/><circle cx=\"15\" cy=\"10.3\" r=\"1.7\"/><path d=\"M9 2.5v6.1M15 2.5v6.1M8 16h8\"/>",
    navArtlib: "<path class=\"t-violet\" d=\"M12 6.5C10.5 5 8 4.5 4 4.5v13c4 0 6.5.5 8 2 1.5-1.5 4-2 8-2v-13c-4 0-6.5.5-8 2z\"/><path d=\"M12 6.5C10.5 5 8 4.5 4 4.5v13c4 0 6.5.5 8 2 1.5-1.5 4-2 8-2v-13c-4 0-6.5.5-8 2z\"/><path d=\"M12 6.5v13\"/>",
    folder: "<path class=\"t-orange\" d=\"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z\"/><path d=\"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z\"/>",
    macroUse: "<rect class=\"t-violet\" x=\"3\" y=\"3.5\" width=\"9\" height=\"8\" rx=\"1.5\"/><rect class=\"t-violet\" x=\"12\" y=\"12.5\" width=\"9\" height=\"8\" rx=\"1.5\"/><rect x=\"3\" y=\"3.5\" width=\"9\" height=\"8\" rx=\"1.5\"/><rect x=\"12\" y=\"12.5\" width=\"9\" height=\"8\" rx=\"1.5\"/><path d=\"M7.5 11.5v5.5H12\"/>",
    part: "<rect class=\"t-teal\" x=\"7\" y=\"7\" width=\"10\" height=\"10\" rx=\"1.5\"/><rect x=\"7\" y=\"7\" width=\"10\" height=\"10\" rx=\"1.5\"/><path d=\"M3 12h4M17 12h4\"/>",
    cursor: "<path class=\"t-blue\" d=\"M5 3l13 7-6 1.8-2.8 6.2z\"/><path d=\"M5 3l13 7-6 1.8-2.8 6.2z\"/>",
    collect: "<rect class=\"t-blue\" x=\"9\" y=\"3\" width=\"11\" height=\"13\" rx=\"1.2\"/><rect x=\"9\" y=\"3\" width=\"11\" height=\"13\" rx=\"1.2\"/><path d=\"M6 6v12.5a1 1 0 0 0 1 1h9\"/><path d=\"M3.5 9.5l7 3.8-3.2 1-1.5 3.4z\"/>",
    bridge: "<rect class=\"t-orange\" x=\"3\" y=\"6\" width=\"18\" height=\"3.5\" rx=\"1\"/><rect x=\"3\" y=\"6\" width=\"18\" height=\"3.5\" rx=\"1\"/><path d=\"M5.5 9.5v4M12 9.5v1.5M18.5 9.5v4\"/><path d=\"M10.6 13.2l2.8-1.2\"/><circle cx=\"5.5\" cy=\"17\" r=\"2.2\"/><circle cx=\"12\" cy=\"17\" r=\"2.2\"/><circle cx=\"18.5\" cy=\"17\" r=\"2.2\"/>",
    rotate: "<path class=\"t-orange\" d=\"M12 12V4.5A7.5 7.5 0 0 1 19.5 12z\"/><path d=\"M19.5 12a7.5 7.5 0 1 1-2.2-5.3\"/><path d=\"M17.6 2.6v4.3h-4.3\"/>",
    mirror: "<path class=\"t-orange\" d=\"M9.5 6v12H3z\"/><path d=\"M12 2.5v19\" stroke-dasharray=\"2 2.2\"/><path d=\"M9.5 6v12H3z\"/><path d=\"M14.5 6v12H21z\"/>",
    trash: "<path class=\"t-red\" d=\"M6.5 7.5h11l-1 12a1.5 1.5 0 0 1-1.5 1.4H9a1.5 1.5 0 0 1-1.5-1.4z\"/><path d=\"M6.5 7.5h11l-1 12a1.5 1.5 0 0 1-1.5 1.4H9a1.5 1.5 0 0 1-1.5-1.4z\"/><path d=\"M4 7.5h16M9.5 7.5V5a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v2.5M10 11v6M14 11v6\"/>",
    copy: "<rect class=\"t-blue\" x=\"8.5\" y=\"8.5\" width=\"11\" height=\"11\" rx=\"1.5\"/><rect x=\"8.5\" y=\"8.5\" width=\"11\" height=\"11\" rx=\"1.5\"/><path d=\"M15.5 8.5V5a.5.5 0 0 0-.5-.5H5a.5.5 0 0 0-.5.5v10a.5.5 0 0 0 .5.5h3.5\"/>",
    paste: "<rect class=\"t-blue\" x=\"5\" y=\"4.5\" width=\"14\" height=\"16.5\" rx=\"1.5\"/><rect x=\"5\" y=\"4.5\" width=\"14\" height=\"16.5\" rx=\"1.5\"/><path d=\"M9 4.5V3h6v1.5M9 10h6M9 14h6\"/>",
    zoomIn: "<circle class=\"t-blue\" cx=\"10.5\" cy=\"10.5\" r=\"6.5\"/><circle cx=\"10.5\" cy=\"10.5\" r=\"6.5\"/><path d=\"M15.4 15.4l5.1 5.1M10.5 7.6v5.8M7.6 10.5h5.8\"/>",
    zoomOut: "<circle class=\"t-blue\" cx=\"10.5\" cy=\"10.5\" r=\"6.5\"/><circle cx=\"10.5\" cy=\"10.5\" r=\"6.5\"/><path d=\"M15.4 15.4l5.1 5.1M7.6 10.5h5.8\"/>",
    hand: "<path class=\"t-blue\" d=\"M8 11h12v4.5a6 6 0 0 1-6 6h-1.5a6 6 0 0 1-4.7-2.3L4.5 15.2z\"/><path d=\"M8 13V6.5a1.5 1.5 0 0 1 3 0V11M11 10.5V5a1.5 1.5 0 0 1 3 0v5.5M14 10.5V6.5a1.5 1.5 0 0 1 3 0V12M17 10.5a1.5 1.5 0 0 1 3 0v5a6 6 0 0 1-6 6h-1.5a6 6 0 0 1-4.7-2.3L4.5 15.2a1.5 1.5 0 0 1 2.3-1.9L8 14.7\"/>",
    grid: "<rect class=\"t-teal\" x=\"3.5\" y=\"3.5\" width=\"17\" height=\"17\" rx=\"2\"/><rect x=\"3.5\" y=\"3.5\" width=\"17\" height=\"17\" rx=\"2\"/><path d=\"M8 8h.01M12 8h.01M16 8h.01M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01\" style=\"stroke-width:var(--sw-dot,1.7)\"/>",
    search: "<circle class=\"t-blue\" cx=\"10.5\" cy=\"10.5\" r=\"6\"/><circle cx=\"10.5\" cy=\"10.5\" r=\"6\"/><path d=\"M15 15l5 5\"/>",
    terminal: "<circle class=\"t-blue\" cx=\"12\" cy=\"8.5\" r=\"4.8\"/><circle cx=\"12\" cy=\"8.5\" r=\"4.8\"/><path d=\"M12 13.3v8.2\"/>",
    terminal2c: "<circle class=\"t-blue\" cx=\"12\" cy=\"12\" r=\"4.3\"/><circle cx=\"12\" cy=\"12\" r=\"4.3\"/><path d=\"M12 2.5v5.2M12 16.3v5.2\"/>",
    terminalDisconnect: "<circle class=\"t-blue\" cx=\"12\" cy=\"7.5\" r=\"3.3\"/><circle cx=\"12\" cy=\"7.5\" r=\"3.3\"/><path d=\"M12 2v2.2M12 10.8v2.6M10 13.4h4M12 21.5v-2.7l4.2-5.6\"/>",
    terminalFuse: "<circle class=\"t-blue\" cx=\"12\" cy=\"7.5\" r=\"3.3\"/><rect class=\"t-blue\" x=\"9.8\" y=\"12.6\" width=\"4.4\" height=\"7\"/><circle cx=\"12\" cy=\"7.5\" r=\"3.3\"/><rect x=\"9.8\" y=\"12.6\" width=\"4.4\" height=\"7\"/><path d=\"M12 2v2.2M12 10.8v10.7\"/>",
    terminal3c: "<circle class=\"t-blue\" cx=\"7.5\" cy=\"12\" r=\"3.3\"/><circle class=\"t-blue\" cx=\"16.5\" cy=\"12\" r=\"3.3\"/><circle cx=\"7.5\" cy=\"12\" r=\"3.3\"/><circle cx=\"16.5\" cy=\"12\" r=\"3.3\"/><path d=\"M10.8 12h2.4M7.5 2.5v6.2M7.5 15.3v6.2M16.5 15.3v6.2\"/>",
    terminal4c: "<circle class=\"t-blue\" cx=\"7.5\" cy=\"12\" r=\"3.3\"/><circle class=\"t-blue\" cx=\"16.5\" cy=\"12\" r=\"3.3\"/><circle cx=\"7.5\" cy=\"12\" r=\"3.3\"/><circle cx=\"16.5\" cy=\"12\" r=\"3.3\"/><path d=\"M10.8 12h2.4M7.5 2.5v6.2M16.5 2.5v6.2M7.5 15.3v6.2M16.5 15.3v6.2\"/>",
    terminalFrame: "<rect class=\"t-blue\" x=\"2.5\" y=\"6.5\" width=\"19\" height=\"11\" rx=\"1.5\"/><rect x=\"2.5\" y=\"6.5\" width=\"19\" height=\"11\" rx=\"1.5\" stroke-dasharray=\"4 1.8 0.6 1.8\" style=\"stroke-width:var(--sw-frame,1)\"/><circle cx=\"8.5\" cy=\"12\" r=\"2.3\"/><circle cx=\"15.5\" cy=\"12\" r=\"2.3\"/><path d=\"M8.5 2.5v7.2M15.5 2.5v7.2M8.5 14.3v7.2M15.5 14.3v7.2\"/>",
    deviceFrame: "<rect class=\"t-teal\" x=\"3.5\" y=\"7\" width=\"17\" height=\"13\" rx=\"1.5\"/><rect x=\"3.5\" y=\"7\" width=\"17\" height=\"13\" rx=\"1.5\" stroke-dasharray=\"3 2\" style=\"stroke-width:var(--sw-frame,1)\"/><circle cx=\"9\" cy=\"10.3\" r=\"1.7\"/><circle cx=\"15\" cy=\"10.3\" r=\"1.7\"/><path d=\"M9 2.5v6.1M15 2.5v6.1M8 16h8\"/>",
    structureFrame: "<rect class=\"t-violet\" x=\"2.5\" y=\"4\" width=\"19\" height=\"16\" rx=\"1.5\"/><rect x=\"2.5\" y=\"4\" width=\"19\" height=\"16\" rx=\"1.5\" stroke-dasharray=\"5 2 1 2\" style=\"stroke-width:var(--sw-frame,1)\"/><path d=\"M2.5 8.5h8V4\"/>",
    cable: "<ellipse class=\"t-orange\" cx=\"12\" cy=\"12\" rx=\"8.2\" ry=\"3.2\"/><path d=\"M8 2.5v19M12 2.5v19M16 2.5v19\"/><ellipse cx=\"12\" cy=\"12\" rx=\"8.2\" ry=\"3.2\"/>",
    conductorDef: "<rect class=\"t-orange\" x=\"3\" y=\"9\" width=\"18\" height=\"6\" rx=\"3\"/><path d=\"M8 2.5v19M16 2.5v19M5.5 14.5l5-5M13.5 14.5l5-5\"/>",
    textField: "<rect class=\"t-violet\" x=\"3.5\" y=\"3.5\" width=\"17\" height=\"17\" rx=\"3.5\"/><path d=\"M7.5 7.5h9M12 7.5V17M9.8 17h4.4\"/>",
    pathText: "<rect class=\"t-violet\" x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><path d=\"M7.5 8h9M7.5 12h7M7.5 16h4.5\"/>",
    cableTable: "<path class=\"t-orange\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><path d=\"M3.5 14.5h5.5M9 9v10.5M12.5 11v7M15 11v7M17.5 11v7\"/><ellipse cx=\"15\" cy=\"14.5\" rx=\"3.8\" ry=\"1.4\"/>",
    connectionTable: "<path class=\"t-blue\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><path d=\"M9 9v10.5M3.5 14.5h17M11 12h6.5M16 10.7l1.5 1.3-1.5 1.3M11 17h6.5M16 15.7l1.5 1.3-1.5 1.3\"/>",
    bomTable: "<path class=\"t-green\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><path d=\"M8.5 9v10.5M6 12h.01M6 17h.01M11 12h7M11 17h5M3.5 14.5h17\"/>",
    terminalDiagram: "<path class=\"t-blue\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><path d=\"M7 9v3M12 9v3M17 9v3M7 16v3.5M12 16v3.5M17 16v3.5\"/><circle cx=\"7\" cy=\"14\" r=\"1.6\"/><circle cx=\"12\" cy=\"14\" r=\"1.6\"/><circle cx=\"17\" cy=\"14\" r=\"1.6\"/>",
    conventionsTable: "<path class=\"t-violet\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><rect x=\"5.5\" y=\"11\" width=\"2.5\" height=\"2.5\" rx=\".5\"/><rect x=\"5.5\" y=\"15.5\" width=\"2.5\" height=\"2.5\" rx=\".5\"/><path d=\"M10.5 12.3h7.5M10.5 16.8h5.5\"/>",
    ioTable: "<path class=\"t-teal\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><path d=\"M3.5 14.5h17M9.5 9v10.5M5 12h3M6.8 10.7 8 12l-1.2 1.3M8 17H5M6.2 15.7 5 17l1.2 1.3M11.5 12h7M11.5 17h5\"/>",
    safetyTable: "<path class=\"t-red\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><path d=\"M5.5 12h4M5.5 16h3M15 10.8l3 1.1v2.6c0 1.9-1.3 3.1-3 3.7-1.7-.6-3-1.8-3-3.7v-2.6z\"/>",
    configTable: "<rect class=\"t-blue\" x=\"3\" y=\"4\" width=\"18\" height=\"16\" rx=\"1.5\"/><rect x=\"3\" y=\"4\" width=\"18\" height=\"16\" rx=\"1.5\"/><path d=\"M3 8.5h18M8.5 4v16M14.5 8.5v11.5\"/><circle cx=\"11.5\" cy=\"14\" r=\".6\"/><circle cx=\"17.5\" cy=\"12\" r=\".6\"/><circle cx=\"17.5\" cy=\"17\" r=\".6\"/>",
    tocTable: "<rect class=\"t-blue\" x=\"4.5\" y=\"3\" width=\"15\" height=\"18\" rx=\"1.5\"/><rect x=\"4.5\" y=\"3\" width=\"15\" height=\"18\" rx=\"1.5\"/><path d=\"M7.5 7.5h5M7.5 11h6M7.5 14.5h6M7.5 18h4M16 11h.5M16 14.5h.5M16 18h.5\"/>",
    changeTable: "<path class=\"t-red\" d=\"M5 4.5h14a1.5 1.5 0 0 1 1.5 1.5v3h-17V6A1.5 1.5 0 0 1 5 4.5z\"/><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9h17\"/><path d=\"M3.5 14.5h17M10 9v10.5M5.2 13 6.7 10.5 8.2 13zM5.2 18 6.7 15.5 8.2 18zM12 12h6M12 17h4.5\"/>",
    plcHardware: "<rect class=\"t-teal\" x=\"3.5\" y=\"6\" width=\"17\" height=\"12\" rx=\"1\"/><rect x=\"3.5\" y=\"6\" width=\"17\" height=\"12\" rx=\"1\"/><path d=\"M8.5 6v12M12.5 6v12M16.5 6v12M5.3 9h1.4M10 9h1M14 9h1M18 9h1\"/>",
    qrCode: "<rect class=\"t-blue\" x=\"4\" y=\"4\" width=\"6\" height=\"6\" rx=\"1\"/><rect x=\"4\" y=\"4\" width=\"6\" height=\"6\" rx=\"1\"/><rect x=\"14\" y=\"4\" width=\"6\" height=\"6\" rx=\"1\"/><rect x=\"4\" y=\"14\" width=\"6\" height=\"6\" rx=\"1\"/><path d=\"M14 14h2.5v2.5H14zM19.5 19.5h.5M14 20h2.5M20 14v2.5\"/>",
    image: "<rect class=\"t-violet\" x=\"3.5\" y=\"5\" width=\"17\" height=\"14\" rx=\"1.5\"/><rect x=\"3.5\" y=\"5\" width=\"17\" height=\"14\" rx=\"1.5\"/><circle cx=\"9\" cy=\"10\" r=\"1.6\"/><path d=\"M4 17.5l5-4.5 4 3 3-2.5 4 3.5\"/>",
    shield: "<rect class=\"t-orange\" x=\"2.5\" y=\"8\" width=\"15\" height=\"8\" rx=\"4\"/><rect x=\"2.5\" y=\"8\" width=\"15\" height=\"8\" rx=\"4\" stroke-dasharray=\"2.2 1.8\"/><path d=\"M5.5 12h9M17.5 12h3.5M21 9.5v5\"/>",
    breakpoint: "<path class=\"t-orange\" d=\"M7 13h10l-5 7z\"/><path d=\"M12 2.5V13\"/><path d=\"M7 13h10l-5 7z\"/>",
    tee: "<circle class=\"t-orange\" cx=\"12\" cy=\"9\" r=\"4.6\"/><path d=\"M2.5 9h19M12 9v12.5\"/><circle cx=\"12\" cy=\"9\" r=\"1.9\" fill=\"currentColor\" stroke=\"none\"/>",
    corner: "<circle class=\"t-orange\" cx=\"7\" cy=\"17\" r=\"3.8\"/><path d=\"M7 2.5V17h14.5\"/>",
    noContact: "<circle class=\"t-teal\" cx=\"12\" cy=\"17\" r=\"2.6\"/><path d=\"M12 2.5V7.5M9.5 7.5H12M12 17v4.5M12 17 7 8.2\"/>",
    chevLeft: "<path d=\"M14.5 6l-6 6 6 6\"/>",
    chevRight: "<path d=\"M9.5 6l6 6-6 6\"/>",
    float: "<rect x=\"8\" y=\"3.5\" width=\"12.5\" height=\"10\" rx=\"1.5\"/><path d=\"M5.5 8h-2v12.5H16v-2\"/>",
    expandAll: "<path d=\"M7 5.5l5 5 5-5M7 12.5l5 5 5-5\"/>",
    collapseAll: "<path d=\"M7 11.5l5-5 5 5M7 18.5l5-5 5 5\"/>",
    follow: "<circle class=\"t-blue\" cx=\"12\" cy=\"12\" r=\"3\"/><circle cx=\"12\" cy=\"12\" r=\"7.5\"/><circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3\"/>",
    popOut: "<rect x=\"3.5\" y=\"7\" width=\"13.5\" height=\"13.5\" rx=\"1.5\"/><path d=\"M12 3.5h8.5V12M20.5 3.5l-9 9\"/>",
    asTab: "<path d=\"M3.5 9h17v11h-17zM3.5 9V5.5h7.5V9\"/>",
    pin: "<path d=\"M9 3.5h6M10 3.5v6L6.5 13h11L14 9.5v-6M12 13v7.5\"/>",
    lock: "<rect class=\"t-orange\" x=\"5\" y=\"10.5\" width=\"14\" height=\"10\" rx=\"1.5\"/><rect x=\"5\" y=\"10.5\" width=\"14\" height=\"10\" rx=\"1.5\"/><path d=\"M8 10.5V7.5a4 4 0 0 1 8 0v3M12 14.5v2.5\"/>",
    unlock: "<rect x=\"5\" y=\"10.5\" width=\"14\" height=\"10\" rx=\"1.5\"/><path d=\"M8 10.5V7.5a4 4 0 0 1 7.6-1.7M12 14.5v2.5\"/>",
    dockIn: "<rect x=\"3.5\" y=\"4\" width=\"17\" height=\"16\" rx=\"1.5\"/><path d=\"M9 4v16\"/>",
    minus: "<path d=\"M6 12h12\"/>",
    layoutReal: "<rect class=\"t-orange\" x=\"3\" y=\"6\" width=\"7.5\" height=\"12\" rx=\"1\"/><rect class=\"t-teal\" x=\"13.5\" y=\"4\" width=\"7.5\" height=\"16\" rx=\"1\"/><rect x=\"3\" y=\"6\" width=\"7.5\" height=\"12\" rx=\"1\"/><path d=\"M3 6l7.5 12M10.5 6 3 18\"/><rect x=\"13.5\" y=\"4\" width=\"7.5\" height=\"16\" rx=\"1\"/><path d=\"M15.5 7h3.5M15.5 17h3.5\"/><circle cx=\"17.25\" cy=\"12\" r=\"1.6\"/>",
    drillPattern: "<rect class=\"t-blue\" x=\"3.5\" y=\"3.5\" width=\"17\" height=\"17\" rx=\"1.5\"/><rect x=\"3.5\" y=\"3.5\" width=\"17\" height=\"17\" rx=\"1.5\"/><circle cx=\"7.5\" cy=\"7.5\" r=\"1.4\"/><circle cx=\"16.5\" cy=\"7.5\" r=\"1.4\"/><circle cx=\"7.5\" cy=\"16.5\" r=\"1.4\"/><circle cx=\"16.5\" cy=\"16.5\" r=\"1.4\"/><rect x=\"9.5\" y=\"10\" width=\"5\" height=\"4\" stroke-dasharray=\"1.5 1.2\"/>",
    typeTag: "<path class=\"t-violet\" d=\"M3.5 6.5h11l6 5.5-6 5.5h-11z\"/><path d=\"M3.5 6.5h11l6 5.5-6 5.5h-11z\"/><path d=\"M6.5 10.5h6M6.5 13.5h4\"/><circle cx=\"15.5\" cy=\"12\" r=\"1\"/>",
    layoutViews: "<rect class=\"t-orange\" x=\"3\" y=\"3.5\" width=\"11\" height=\"12\" rx=\"1\"/><rect x=\"3\" y=\"3.5\" width=\"11\" height=\"12\" rx=\"1\"/><rect x=\"16.5\" y=\"3.5\" width=\"4.5\" height=\"12\" rx=\"1\"/><path d=\"M3 19.5h11M3 18v3M14 18v3M5 19.5l-1 .01M12 19.5l1 .01\"/><path d=\"M5.5 7h6M5.5 10h6\"/>",
    plateDrawing: "<rect class=\"t-blue\" x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"1.5\"/><rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"1.5\"/><rect x=\"7\" y=\"6\" width=\"10\" height=\"9\"/><circle cx=\"9\" cy=\"8\" r=\".9\"/><circle cx=\"15\" cy=\"8\" r=\".9\"/><circle cx=\"9\" cy=\"13\" r=\".9\"/><circle cx=\"15\" cy=\"13\" r=\".9\"/><path d=\"M7 18h10M7 17v2M17 17v2\"/>",
    plateDxf: "<path class=\"t-green\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4\"/><path d=\"M8.5 17.5 11 11l4 4\"/><rect x=\"7.5\" y=\"16.5\" width=\"2\" height=\"2\"/><rect x=\"10\" y=\"10\" width=\"2\" height=\"2\"/><rect x=\"14\" y=\"14\" width=\"2\" height=\"2\"/>",
    plantDoc: "<rect class=\"t-teal\" x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"1.5\"/><rect x=\"5\" y=\"3\" width=\"14\" height=\"18\" rx=\"1.5\"/><path d=\"M8 3v18\"/><rect x=\"11\" y=\"7\" width=\"5\" height=\"7\" rx=\".5\"/><path d=\"M13.5 9.5v2M11 17h5\"/>",
    compare: "<rect class=\"t-orange\" x=\"9\" y=\"6\" width=\"11.5\" height=\"14.5\" rx=\"1.5\"/><path d=\"M6 17.5H4.5A1.5 1.5 0 0 1 3 16V4.5A1.5 1.5 0 0 1 4.5 3H14a1.5 1.5 0 0 1 1.5 1.5V6\"/><rect x=\"9\" y=\"6\" width=\"11.5\" height=\"14.5\" rx=\"1.5\"/><path d=\"M12 11.5c0-1 1-1.6 1.8-1.2.4-.9 1.9-.9 2.3 0 .9-.3 1.8.4 1.6 1.3.6.5.4 1.7-.4 1.8-.2.9-1.3 1.1-1.9.6-.5.6-1.6.6-2 0-.9.3-1.7-.5-1.4-1.4z\"/><path d=\"M12 16.5h5.5\"/>",
    plcCode: "<path class=\"t-violet\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4\"/><path d=\"M10 11l-2 2.5 2 2.5M14 11l2 2.5-2 2.5\"/>",
    saveAs: "<path class=\"t-blue\" d=\"M4 4h10l3 3v4L11 17v3H5a1 1 0 0 1-1-1z\"/><path d=\"M11 20H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h10l3 3v3\"/><path d=\"M7 4v4.5h6.5V4\"/><path d=\"M13 20v-2.5l6-6 2.5 2.5-6 6z\"/>",
    dxf: "<path class=\"t-teal\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4\"/><path d=\"M8.5 18v-5h6M8.5 15.5h3.5\"/><circle cx=\"14.5\" cy=\"17\" r=\"1.6\"/>",
    dxfSheet: "<path class=\"t-teal\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4\"/><path d=\"M8.5 11h7v7h-7z\"/><path d=\"M8.5 15.5h7\"/>",
    dwg: "<path class=\"t-teal\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4\"/><path d=\"M8.5 13.5 12 17l3.5-3.5M12 10v7\"/>",
    pdfSheet: "<path class=\"t-violet\" d=\"M6 3h8l4 4v14H6z\"/><path d=\"M6 3h8l4 4v14H6z\"/><path d=\"M14 3v4h4\"/><path d=\"M10.5 12.5 12.5 11v7M10.5 18h4\"/>",
    more: "<path d=\"M6 12h.01M12 12h.01M18 12h.01\" style=\"stroke-width:2.6\"/>",
    close: "<path d=\"M6.5 6.5l11 11M17.5 6.5l-11 11\"/>",
    jumpBack: "<path d=\"M9.5 6.5L4 12l5.5 5.5M4.5 12H15a5 5 0 0 1 5 5v1\"/>",
    jumpForward: "<path d=\"M14.5 6.5L20 12l-5.5 5.5M19.5 12H9a5 5 0 0 0-5 5v1\"/>",
    expand: "<path d=\"M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5\"/>",
    shrink: "<path d=\"M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5\"/>",
    // documents (Docs, 2026-12-17): status (stack, folder, trash), main menu and a document's actions
    stack: "<rect class=\"t-blue\" x=\"5\" y=\"8.5\" width=\"14\" height=\"11.5\" rx=\"1.5\"/><rect x=\"5\" y=\"8.5\" width=\"14\" height=\"11.5\" rx=\"1.5\"/><path d=\"M6.5 6h11M8 3.5h8\"/>",
    inbox: "<path class=\"t-blue\" d=\"M4 13h4l1.5 2.5h5L16 13h4v5.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5z\"/><path d=\"M4 13h4l1.5 2.5h5L16 13h4M4 13l2.5-8h11l2.5 8v5.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5z\"/>",
    tasks: "<path class=\"t-green\" d=\"M4 5h4v4H4zM4 15h4v4H4z\"/><path d=\"M4 5h4v4H4zM4 15h4v4H4zM11 7h9M11 17h9M5 7l1 1 2.5-2.5\"/>",
    mail: "<rect class=\"t-blue\" x=\"3.5\" y=\"5.5\" width=\"17\" height=\"13\" rx=\"1.5\"/><rect x=\"3.5\" y=\"5.5\" width=\"17\" height=\"13\" rx=\"1.5\"/><path d=\"M4 6.5l8 6 8-6\"/>",
    download: "<path d=\"M12 4v11M7.5 10.5 12 15l4.5-4.5M5 20h14\"/>",
    upload: "<path d=\"M12 15V4M7.5 8.5 12 4l4.5 4.5M5 20h14\"/>",
    reply: "<path class=\"t-blue\" d=\"M9.5 4.5 4 10l5.5 5.5V12H13a6.5 6.5 0 0 1 6.5 6.5v1A9 9 0 0 0 13 8H9.5z\"/><path d=\"M9.5 4.5 4 10l5.5 5.5V12H13a6.5 6.5 0 0 1 6.5 6.5v1A9 9 0 0 0 13 8H9.5z\"/>",
    reload: "<path d=\"M19.5 12a7.5 7.5 0 1 1-2.2-5.3\"/><path d=\"M17.6 2.6v4.3h-4.3\"/>",
    clock: "<circle class=\"t-orange\" cx=\"12\" cy=\"12\" r=\"8.5\"/><circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M12 7v5l3.5 2\"/>",
    check: "<path d=\"M5 12.5l4.5 4.5L19 7.5\"/>",
    fileIn: "<path class=\"t-orange\" d=\"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z\"/><path d=\"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z\"/><path d=\"M9 13l2 2 4-4\"/>",
    split: "<circle cx=\"7\" cy=\"7\" r=\"2.5\"/><circle cx=\"7\" cy=\"17\" r=\"2.5\"/><path d=\"M9 8.5l11 8M9 15.5l11-8\"/>",
    restore: "<path d=\"M4.5 4v5h5\"/><path d=\"M5 9a7.5 7.5 0 1 1 1.6 8.3\"/>",
    scanDoc: "<rect class=\"t-blue\" x=\"8\" y=\"7\" width=\"8\" height=\"10\" rx=\"1\"/><path d=\"M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4\"/><rect x=\"8\" y=\"7\" width=\"8\" height=\"10\" rx=\"1\"/><path d=\"M10 10h4M10 13h3\"/>",
    admin: "<path class=\"t-blue\" d=\"M12 3.5l7 3v5c0 4.3-2.9 7.6-7 9.5-4.1-1.9-7-5.2-7-9.5v-5z\"/><path d=\"M12 3.5l7 3v5c0 4.3-2.9 7.6-7 9.5-4.1-1.9-7-5.2-7-9.5v-5z\"/><path d=\"M9 12l2 2 4-4\"/>"
  };
  const STYLES = ["fine", "accent", "grey", "colour", "solid"];
  // The style each colour scheme prefers when the user leaves the choice on "automatic".
  const PREFERRED = { "werkbank-light": "fine", "werkbank-dark": "fine", wbLight: "fine", wbDark: "fine" };  // SolveCraft env names and wb-themes ids
  // Sharp at 100 % (convention "Icons"): every horizontal and vertical line of the outline on a pixel middle (x.5),
  // half a unit towards the middle of the icon; every point with the same coordinate (arc, corner, circle centre, the
  // tone) moves with it. Diagonals, arcs and circles stay as drawn. Same mechanism as PlanQ crispicon.ts.
  const NUM = /-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?/gi;
  const ARITY = { M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, Q: 4, T: 2, A: 7, Z: 0 };
  function parsePath(d) {
    const out = [];
    const re = /([MLHVCSQTAZmlhvcsqtaz])([^MLHVCSQTAZmlhvcsqtaz]*)/g;
    let x = 0, y = 0, sx = 0, sy = 0, m;
    while ((m = re.exec(d))) {
      const up = m[1].toUpperCase();
      const rel = m[1] !== up;
      const nums = (m[2].match(NUM) || []).map(Number);
      if (up === "Z") { out.push({ c: "Z", v: [] }); x = sx; y = sy; continue; }
      const n = ARITY[up];
      for (let i = 0, first = true; i + n <= nums.length; i += n, first = false) {
        const a = nums.slice(i, i + n);
        const c = up === "M" && !first ? "L" : up;
        if (c === "H") { x = rel ? x + a[0] : a[0]; out.push({ c: c, v: [x] }); }
        else if (c === "V") { y = rel ? y + a[0] : a[0]; out.push({ c: c, v: [y] }); }
        else if (c === "A") {
          const ex = rel ? x + a[5] : a[5], ey = rel ? y + a[6] : a[6];
          out.push({ c: c, v: [a[0], a[1], a[2], a[3], a[4], ex, ey] }); x = ex; y = ey;
        } else {
          const v = a.map(function (q, k) { return rel ? q + (k % 2 ? y : x) : q; });
          out.push({ c: c, v: v }); x = v[v.length - 2]; y = v[v.length - 1];
        }
        if (c === "M") { sx = x; sy = y; }
      }
    }
    return out;
  }
  function straightLines(cmds, xs, ys) {
    let x = 0, y = 0, sx = 0, sy = 0;
    function line(nx, ny) { if (nx === x && ny !== y) xs.add(x); if (ny === y && nx !== x) ys.add(y); }
    cmds.forEach(function (cmd) {
      const c = cmd.c, v = cmd.v;
      if (c === "M") { x = sx = v[0]; y = sy = v[1]; return; }
      if (c === "Z") { line(sx, sy); x = sx; y = sy; return; }
      const nx = c === "H" ? v[0] : c === "V" ? x : v[v.length - 2];
      const ny = c === "V" ? v[0] : c === "H" ? y : v[v.length - 1];
      if (c === "L" || c === "H" || c === "V") line(nx, ny);
      x = nx; y = ny;
    });
  }
  function fmt(n) { return String(Math.round(n * 1000) / 1000); }
  function writePath(cmds, mx, my) {
    return cmds.map(function (cmd) {
      const c = cmd.c, v = cmd.v;
      if (c === "Z") return "Z";
      if (c === "H") return "H" + fmt(mx(v[0]));
      if (c === "V") return "V" + fmt(my(v[0]));
      if (c === "A") return "A" + [v[0], v[1], v[2], v[3], v[4], mx(v[5]), my(v[6])].map(fmt).join(" ");
      return c + v.map(function (q, k) { return fmt(k % 2 ? my(q) : mx(q)); }).join(" ");
    }).join("");
  }
  function shiftMap(values) {
    const map = new Map();
    values.forEach(function (v) {
      if (Math.abs(v - Math.floor(v) - 0.5) < 1e-6) return;
      map.set(v, Number.isInteger(v) ? (v < 12 ? v + 0.5 : v - 0.5) : Math.floor(v) + 0.5);
    });
    return function (n) { return map.has(n) ? map.get(n) : n; };
  }
  const TAG = /<(path|rect|circle|ellipse|line)\b([^>]*?)\/>/g;
  function attrsOf(s) {
    const a = {};
    s.replace(/([a-z-]+)="([^"]*)"/g, function (_, k, v) { a[k] = v; });
    return a;
  }
  function crisp(body) {
    const xs = new Set(), ys = new Set();
    body.replace(TAG, function (whole, tag, attrs) {
      if (/class="t-/.test(attrs)) return whole;
      const a = attrsOf(attrs);
      if (tag === "path" && a.d) straightLines(parsePath(a.d), xs, ys);
      else if (tag === "rect") {
        const x = Number(a.x || 0), y = Number(a.y || 0);
        xs.add(x).add(x + Number(a.width)); ys.add(y).add(y + Number(a.height));
      } else if (tag === "line") {
        if (a.x1 === a.x2) xs.add(Number(a.x1));
        if (a.y1 === a.y2) ys.add(Number(a.y1));
      }
      return whole;
    });
    const mx = shiftMap(xs), my = shiftMap(ys);
    function set(s, name, f) {
      return s.replace(new RegExp("\\b" + name + '="([^"]*)"'), function (_, v) { return name + '="' + fmt(f(Number(v))) + '"'; });
    }
    return body.replace(TAG, function (whole, tag, attrs) {
      let out = attrs;
      if (tag === "path") {
        out = out.replace(/\bd="([^"]*)"/, function (w, d) {
          const cmds = parsePath(d), moved = writePath(cmds, mx, my);
          return moved === writePath(cmds, Number, Number) ? w : 'd="' + moved + '"';
        });
      } else if (tag === "rect") {
        const a = attrsOf(attrs);
        const x = Number(a.x || 0), y = Number(a.y || 0), w = Number(a.width || 0), h = Number(a.height || 0);
        const nx = mx(x), ny = my(y);
        out = set(set(set(set(out, "x", function () { return nx; }), "y", function () { return ny; }),
          "width", function () { return mx(x + w) - nx; }), "height", function () { return my(y + h) - ny; });
        if (!/\bx="/.test(attrs) && nx !== 0) out += ' x="' + fmt(nx) + '"';
        if (!/\by="/.test(attrs) && ny !== 0) out += ' y="' + fmt(ny) + '"';
      } else if (tag === "line") out = set(set(set(set(out, "x1", mx), "x2", mx), "y1", my), "y2", my);
      else out = set(set(out, "cx", mx), "cy", my);
      return out === attrs ? whole : "<" + tag + out + "/>";
    });
  }
  const CRISP = {};
  function wbIcon(name, extraClass) {
    if (ICONS[name] === undefined) return "";
    const body = CRISP[name] || (CRISP[name] = crisp(ICONS[name]));
    const hue = /class="t-(blue|orange|green|violet|teal|red)"/.exec(body);
    const cls = "wb-ico" + (hue ? " h-" + hue[1] : "") + (extraClass ? " " + extraClass : "");
    return '<svg class="' + cls + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + body + "</svg>";
  }
  wbIcon.names = Object.keys(ICONS);
  wbIcon.crisp = crisp;
  wbIcon.styles = STYLES.slice();
  wbIcon.style = function (choice, scheme) {
    if (choice && choice !== "auto" && STYLES.includes(choice)) return choice;
    return PREFERRED[scheme] || "colour";
  };
  // Fills every element with data-wb-icon="name" below root (default: the whole document).
  wbIcon.apply = function (root) {
    (root || document).querySelectorAll("[data-wb-icon]").forEach(function (el) {
      el.innerHTML = wbIcon(el.getAttribute("data-wb-icon"));
    });
  };
  window.wbIcon = wbIcon;
})();
