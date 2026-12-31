// Adresin ilk parçası -> yükleyici. Bilinmeyen adres genel bakışa düşer.
import { devices, integrations, settings } from "./admin.js";
import { blocks, data, projects, record, tests } from "./authoring.js";
import { audit, batch, desk, history, proposals, reports, run } from "./results.js";
import { plans, suites } from "./running.js";

const ROUTES = { "": desk, tests, runs: run, projects, record, devices, blocks, data, settings, suites, plans,
  batches: batch, history, proposals, audit, integrations, reports };

export const loaderFor = (page) => ROUTES[page] || desk;
