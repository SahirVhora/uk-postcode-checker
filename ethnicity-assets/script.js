const statusEl = document.getElementById("status");
const refreshBtn = document.getElementById("refreshBtn");
const inputEl = document.getElementById("postcodeInput");
const searchBtn = document.getElementById("searchBtn");
const resultTitleEl = document.getElementById("resultTitle");
const summaryEl = document.getElementById("resultSummary");
const rowsEl = document.getElementById("resultRows");
const barsEl = document.getElementById("bars");

let dataset = [];

function normOutcode(postcode) {
  return String(postcode || "").trim().toUpperCase().split(" ")[0];
}

function formatInt(x) {
  return new Intl.NumberFormat("en-GB").format(Number(x || 0));
}

function renderEmpty(message) {
  resultTitleEl.textContent = `Results`;
  summaryEl.textContent = message;
  rowsEl.innerHTML = `<tr><td colspan="3">No data</td></tr>`;
  barsEl.innerHTML = "";
}

function renderResult(row) {
  const postcode = row.postcode;
  const total = row.total_population;
  const counts = row.counts || {};
  const pct = row.percentages || {};

  resultTitleEl.textContent = `Results for ${postcode}`;
  const geo = row.geography_code ? ` | ${row.geography_code}` : "";
  summaryEl.textContent = `Total population: ${formatInt(total)}${geo}`;

  const order = ["white", "asian", "black", "mixed", "other"];
  rowsEl.innerHTML = order
    .map(
      (k) => `
      <tr>
        <td>${k.charAt(0).toUpperCase() + k.slice(1)}</td>
        <td>${formatInt(counts[k])}</td>
        <td>${Number(pct[k] || 0).toFixed(2)}%</td>
      </tr>
    `
    )
    .join("");

  barsEl.innerHTML = order
    .map(
      (k) => `
      <div class="bar-row">
        <span>${k.charAt(0).toUpperCase() + k.slice(1)}</span>
        <div class="bar-track">
          <div class="bar-fill tone-${k}" style="width:${Math.max(0, Math.min(100, Number(pct[k] || 0)))}%"></div>
        </div>
        <span>${Number(pct[k] || 0).toFixed(1)}%</span>
      </div>
    `
    )
    .join("");
}

function runSearch() {
  const q = normOutcode(inputEl.value);
  if (!q) {
    renderEmpty("Enter a postcode to search.");
    return;
  }

  const row = dataset.find((r) => normOutcode(r.postcode) === q);
  if (row) {
    renderResult(row);
    return;
  }

  summaryEl.textContent = `No local row for ${q}. Fetching from live ONS source...`;
  fetch(`/api/ethnicity?postcode=${encodeURIComponent(inputEl.value.trim())}`, { cache: "no-store" })
    .then((res) => res.json())
    .then((payload) => {
      if (!payload.ok || !payload.row) {
        renderEmpty(payload.error || `No ethnicity row found for ${q}.`);
        return;
      }
      dataset = [...dataset.filter((r) => normOutcode(r.postcode) !== normOutcode(payload.row.postcode)), payload.row];
      dataset.sort((a, b) => normOutcode(a.postcode).localeCompare(normOutcode(b.postcode)));
      renderResult(payload.row);
      statusEl.textContent = `Live fetch success for ${payload.row.query_postcode || payload.row.postcode}.`;
    })
    .catch(() => {
      renderEmpty(`Live lookup failed for ${q}. Check internet or try another postcode.`);
    });
}

async function load() {
  try {
    const res = await fetch("./data/ethnicity_by_postcode.json", { cache: "no-store" });
    if (!res.ok) throw new Error("Bad response");
    const payload = await res.json();
    dataset = payload.rows || [];
    statusEl.textContent = `Loaded ${dataset.length} postcode rows from ethnicity dataset.`;
    if (dataset.length) {
      inputEl.value = dataset[0].postcode;
      runSearch();
    } else {
      renderEmpty("Dataset loaded but empty.");
    }
  } catch {
    statusEl.textContent =
      "Could not load data/ethnicity_by_postcode.json. Run: python3 -m pipeline.ethnicity_explorer ethnicity-seed-demo";
    renderEmpty("No dataset loaded.");
  }
}

refreshBtn.addEventListener("click", load);
searchBtn.addEventListener("click", runSearch);
inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter") runSearch();
});

load();
