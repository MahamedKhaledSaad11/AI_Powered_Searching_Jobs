export const BACKEND_BASE_URL = "http://127.0.0.1:8765";

/**
 * Modular platform adapters registry.
 * Adding a future platform (e.g. Upwork, Bahr, Kafiil) only requires adding
 * a new adapter entry here plus its corresponding parser script in parsers/.
 */
export const PLATFORM_ADAPTERS = [
  {
    id: "mostaql",
    nameAr: "مستقل",
    listingUrl: "https://mostaql.com/projects?category=development",
    urlPrefix: "https://mostaql.com/projects",
    parserFile: "parsers/mostaql.js",
    globalKey: "__RADAR_MOSTAQL__",
  },
  {
    id: "khamsat",
    nameAr: "خمسات",
    listingUrl: "https://khamsat.com/community/requests",
    urlPrefix: "https://khamsat.com/community/requests",
    parserFile: "parsers/khamsat.js",
    globalKey: "__RADAR_KHAMSAT__",
  },
];
