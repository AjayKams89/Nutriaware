/* ==========================================================================
   NutriAware – Explore Nutrition, 9-Unit Calculator & Comparison Controller
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  if (!document.getElementById("nxFoodGrid")) return;
  initExploreNutrition();
});

const NX_STORAGE_KEY = "nutriaware_explorer_selected_v2";

function nxEsc(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function nxLoadLocal() {
  try {
    const p = JSON.parse(localStorage.getItem(NX_STORAGE_KEY) || "[]");
    return Array.isArray(p) ? p : [];
  } catch {
    return [];
  }
}

function nxSaveLocal(items) {
  try {
    localStorage.setItem(NX_STORAGE_KEY, JSON.stringify(items));
  } catch {
    // ignore
  }
}

async function initExploreNutrition() {
  const nutSearch = document.getElementById("nxNutrientSearch");
  const nutCheckboxes = Array.from(document.querySelectorAll(".nx-nut-cb"));
  const catPills = document.querySelectorAll(".nx-cat-pill");
  const selectAllBtn = document.getElementById("nxSelectAllBtn");
  const clearNutBtn = document.getElementById("nxClearNutBtn");
  const matchRadios = document.querySelectorAll('input[name="nxMatchMode"]');
  const minAmountInput = document.getElementById("nxMinAmount");
  const chipsWrap = document.getElementById("nxSelectedChips");

  const foodSearch = document.getElementById("nxFoodSearch");
  const catSelect = document.getElementById("nxCategoryFilter");
  const dietSelect = document.getElementById("nxDietFilter");
  const originSelect = document.getElementById("nxOriginFilter");
  const prepSelect = document.getElementById("nxPrepFilter");
  const presetSelect = document.getElementById("nxPresetFilter");
  const minKcalInput = document.getElementById("nxMinKcal");
  const maxKcalInput = document.getElementById("nxMaxKcal");
  const sortSelect = document.getElementById("nxSortSelect");

  const loadingEl = document.getElementById("nxLoading");
  const gridEl = document.getElementById("nxFoodGrid");
  const emptyEl = document.getElementById("nxEmptyState");
  const countEl = document.getElementById("nxFoodCount");
  const pagEl = document.getElementById("nxPagination");
  const pageInfo = document.getElementById("nxPageInfo");
  const prevBtn = document.getElementById("nxPrevPage");
  const nextBtn = document.getElementById("nxNextPage");
  const resetBtn = document.getElementById("nxResetFiltersBtn");

  const compareBtn = document.getElementById("nxCompareBtn");
  const compareCount = document.getElementById("nxCompareCount");
  const comparePanel = document.getElementById("nxComparePanel");
  const compareTableWrap = document.getElementById("nxCompareTableWrap");
  const clearCompareBtn = document.getElementById("nxClearCompareBtn");

  const selectedListEl = document.getElementById("nxSelectedList");
  const totalsSection = document.getElementById("nxTotalsSection");
  const clearSelectedBtn = document.getElementById("nxClearSelectedBtn");
  const saveTrackerBtn = document.getElementById("nxSaveTrackerBtn");

  const detailModal = document.getElementById("nxDetailModal");
  const closeDetailBtn = document.getElementById("nxCloseDetailBtn");

  let compareChart = null;
  let searchTimer = null;

  let state = {
    page: 1,
    totalPages: 1,
    compareIds: new Set(),
    selectedFoods: nxLoadLocal(),
  };

  if (window.NX_LOGGED_IN && !state.selectedFoods.length) {
    try {
      const r = await fetch(`/api/explorer/selections?date=${encodeURIComponent(window.NX_TODAY)}`);
      const d = await r.json();
      if (d.ok && d.items.length) {
        state.selectedFoods = d.items;
        nxSaveLocal(d.items);
      }
    } catch {
      // fallback to local
    }
  }

  const getSelectedNutrients = () => nutCheckboxes.filter((c) => c.checked).map((c) => c.value);

  const renderNutrientChips = () => {
    const checked = nutCheckboxes.filter((c) => c.checked);
    chipsWrap.innerHTML = checked
      .map(
        (c) => `<button type="button" class="quick-chip nx-chip-rm" data-slug="${c.value}">${nxEsc(c.dataset.name)} &times;</button>`
      )
      .join("");
    chipsWrap.querySelectorAll(".nx-chip-rm").forEach((b) => {
      b.addEventListener("click", () => {
        const cb = nutCheckboxes.find((c) => c.value === b.dataset.slug);
        if (cb) cb.checked = false;
        state.page = 1;
        renderNutrientChips();
        fetchFoods();
      });
    });
  };

  const fetchFoods = async () => {
    const selNuts = getSelectedNutrients();
    const matchMode = document.querySelector('input[name="nxMatchMode"]:checked')?.value || "all";
    const params = new URLSearchParams({
      nutrients: selNuts.join(","),
      match: matchMode,
      min_amount: minAmountInput.value || "0",
      q: foodSearch.value.trim(),
      category: catSelect.value,
      diet: dietSelect.value,
      origin: originSelect.value,
      prep: prepSelect.value,
      preset: presetSelect.value,
      sort: sortSelect.value,
      page: String(state.page),
      per_page: "18",
    });
    if (minKcalInput.value) params.set("min_kcal", minKcalInput.value);
    if (maxKcalInput.value) params.set("max_kcal", maxKcalInput.value);

    loadingEl.style.display = "grid";
    gridEl.innerHTML = "";
    emptyEl.style.display = "none";

    try {
      const res = await fetch(`/api/explorer/foods?${params.toString()}`);
      const data = await res.json();
      loadingEl.style.display = "none";

      if (!data.ok || !data.foods.length) {
        countEl.textContent = "0 foods";
        emptyEl.style.display = "block";
        pagEl.style.display = "none";
        return;
      }

      state.totalPages = data.total_pages;
      countEl.textContent = `${data.total.toLocaleString()} verified foods`;
      pageInfo.textContent = `Page ${data.page} of ${data.total_pages}`;
      prevBtn.disabled = data.page <= 1;
      nextBtn.disabled = data.page >= data.total_pages;
      pagEl.style.display = data.total_pages > 1 ? "flex" : "none";

      renderFoods(data.foods, selNuts);
    } catch (err) {
      console.error("Explorer fetch error:", err);
      loadingEl.style.display = "none";
      emptyEl.style.display = "block";
    }
  };

  const renderFoods = (foods, selNuts) => {
    const addedSet = new Set(state.selectedFoods.map((s) => s.food_id));
    gridEl.innerHTML = foods
      .map((f) => {
        const n = f.nutrients || {};
        const fmt = (slug, label) => {
          const o = n[slug];
          if (!o || o.amount === null || o.amount === undefined) return `${label}: Not Available`;
          return `${o.name || label}: <strong>${Number(o.amount).toFixed(o.amount >= 10 ? 1 : 2)} ${o.unit}</strong>`;
        };
        const extraHtml = selNuts
          .filter((s) => !["energy-kcal", "protein", "carbohydrates", "total-fat", "dietary-fibre"].includes(s))
          .map((s) => `<span class="saas-pill">${fmt(s, s)}</span>`)
          .join("");

        const isAdded = addedSet.has(f.id);
        const isCmp = state.compareIds.has(f.id);

        return `
          <article class="saas-card" style="display:flex;flex-direction:column;gap:0.55rem;padding:1rem;">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.5rem;">
              <div>
                <h3 style="font-size:0.95rem;margin:0 0 0.25rem;">${nxEsc(f.name)}</h3>
                <div style="display:flex;flex-wrap:wrap;gap:0.3rem;">
                  <span class="saas-pill">${nxEsc(f.category_name)}</span>
                  <span class="tag-chip">${nxEsc(f.diet_type)}</span>
                  <span class="tag-chip">${nxEsc(f.preparation_state)}</span>
                  ${f.is_indian ? '<span class="tag-chip">Indian</span>' : ""}
                </div>
              </div>
            </div>

            <div style="font-size:0.8rem;display:grid;grid-template-columns:1fr 1fr;gap:0.3rem;background:var(--bg-app);padding:0.55rem;border-radius:8px;">
              <div>${fmt("energy-kcal", "Energy")}</div>
              <div>${fmt("protein", "Protein")}</div>
              <div>${fmt("carbohydrates", "Carbs")}</div>
              <div>${fmt("total-fat", "Fat")}</div>
              <div style="grid-column:span 2;">${fmt("dietary-fibre", "Fibre")}</div>
            </div>

            ${extraHtml ? `<div style="display:flex;flex-wrap:wrap;gap:0.3rem;">${extraHtml}</div>` : ""}

            <div style="font-size:0.74rem;color:var(--text-muted);">
              Source: ${nxEsc(f.source_name)}
            </div>

            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:auto;padding-top:0.45rem;border-top:1px solid var(--border-subtle);gap:0.35rem;flex-wrap:wrap;">
              <div style="display:flex;gap:0.55rem;align-items:center;">
                <label style="font-size:0.78rem;display:inline-flex;align-items:center;gap:0.25rem;cursor:pointer;">
                  <input type="checkbox" class="nx-cmp-cb" value="${f.id}" ${isCmp ? "checked" : ""} /> Compare
                </label>
                <button type="button" class="saas-link nx-detail-btn" data-id="${f.id}" style="background:none;border:none;padding:0;cursor:pointer;">Details</button>
              </div>
              <button type="button" class="btn btn-sm ${isAdded ? "btn-secondary" : "btn-primary"} nx-add-btn" data-id="${f.id}">
                ${isAdded ? "Selected (Remove)" : "+ Select Food"}
              </button>
            </div>
          </article>
        `;
      })
      .join("");

    gridEl.querySelectorAll(".nx-cmp-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        const id = parseInt(cb.value, 10);
        if (cb.checked) {
          if (state.compareIds.size >= 5) {
            cb.checked = false;
            return;
          }
          state.compareIds.add(id);
        } else {
          state.compareIds.delete(id);
        }
        compareCount.textContent = String(state.compareIds.size);
        compareBtn.disabled = state.compareIds.size < 2;
      });
    });

    gridEl.querySelectorAll(".nx-detail-btn").forEach((b) => {
      b.addEventListener("click", () => openFoodDetail(b.dataset.id));
    });

    gridEl.querySelectorAll(".nx-add-btn").forEach((b) => {
      b.addEventListener("click", () => {
        const fid = parseInt(b.dataset.id, 10);
        const fObj = foods.find((x) => x.id === fid);
        if (!fObj) return;
        const exIdx = state.selectedFoods.findIndex((s) => s.food_id === fid);
        if (exIdx >= 0) {
          state.selectedFoods.splice(exIdx, 1);
          b.classList.remove("btn-secondary");
          b.classList.add("btn-primary");
          b.textContent = "+ Select Food";
        } else {
          state.selectedFoods.push({ food_id: fObj.id, name: fObj.name, quantity: 100, unit_type: "g", servings: fObj.servings });
          b.classList.remove("btn-primary");
          b.classList.add("btn-secondary");
          b.textContent = "Selected (Remove)";
        }
        nxSaveLocal(state.selectedFoods);
        renderSelected();
        recalculate();
      });
    });
  };

  async function openFoodDetail(foodId) {
    const res = await fetch(`/api/explorer/food/${foodId}`);
    const data = await res.json();
    if (!data.ok) return;
    document.getElementById("nxDetailTitle").textContent = data.food.name;
    document.getElementById("nxDetailMeta").textContent = `${data.food.category_name} • ${data.food.diet_type} • ${data.food.preparation_state} • Source: ${data.food.source_name}`;
    const rows = data.nutrients
      .map((n) => `<tr><td>${nxEsc(n.category_name)}</td><td><strong>${nxEsc(n.name)}</strong></td><td>${n.amount_per_100g !== null ? `${n.amount_per_100g} ${n.unit}` : "<span style='color:var(--text-muted);'>Not Available</span>"}</td></tr>`)
      .join("");
    document.getElementById("nxDetailBody").innerHTML = `<table><thead><tr><th>Category</th><th>Nutrient</th><th>Per 100g</th></tr></thead><tbody>${rows}</tbody></table>`;
    detailModal.hidden = false;
    detailModal.classList.add("open");
  }

  closeDetailBtn?.addEventListener("click", () => {
    detailModal.classList.remove("open");
    detailModal.hidden = true;
  });

  const renderSelected = () => {
    if (!state.selectedFoods.length) {
      selectedListEl.innerHTML = `<p style="font-size:0.88rem;color:var(--text-muted);margin:0;">No foods selected yet. Click <strong>+ Add Food</strong> on any food card above.</p>`;
      totalsSection.style.display = "none";
      return;
    }

    totalsSection.style.display = "block";
    const units = [
      ["g", "Grams (g)"],
      ["kg", "Kilograms (kg)"],
      ["ml", "Millilitres (ml)"],
      ["l", "Litres (l)"],
      ["cup", "Cups"],
      ["tbsp", "Tablespoons"],
      ["tsp", "Teaspoons"],
      ["piece", "Pieces"],
      ["serving", "Servings"],
    ];

    selectedListEl.innerHTML = state.selectedFoods
      .map((item, idx) => {
        const opts = units
          .map(([u, lbl]) => {
            const match = (item.servings || []).find((s) => s.unit_type === u);
            const text = match && !["g", "kg", "ml", "l"].includes(u) ? `${lbl} (${match.grams_equivalent}g)` : lbl;
            return `<option value="${u}" ${item.unit_type === u ? "selected" : ""}>${nxEsc(text)}</option>`;
          })
          .join("");

        return `
          <div class="nx-selected-row" data-idx="${idx}">
            <strong style="font-size:0.88rem;">${nxEsc(item.name)}</strong>
            <div style="display:flex;align-items:center;gap:0.3rem;">
              <button type="button" class="btn btn-outline btn-sm nx-step-dec" style="padding:0.2rem 0.5rem;">-</button>
              <input type="number" class="form-control nx-qty-in" style="height:32px;text-align:center;" min="0.1" max="5000" step="any" value="${item.quantity}" />
              <button type="button" class="btn btn-outline btn-sm nx-step-inc" style="padding:0.2rem 0.5rem;">+</button>
            </div>
            <select class="form-control nx-unit-sel" style="height:32px;">${opts}</select>
            <button type="button" class="btn btn-danger-soft btn-sm nx-rm-btn">&times;</button>
          </div>`;
      })
      .join("");

    selectedListEl.querySelectorAll(".nx-selected-row").forEach((row) => {
      const idx = parseInt(row.dataset.idx, 10);
      const qtyIn = row.querySelector(".nx-qty-in");
      const unitSel = row.querySelector(".nx-unit-sel");

      const updateQty = (val) => {
        if (val > 0) {
          state.selectedFoods[idx].quantity = val;
          qtyIn.value = String(val);
          nxSaveLocal(state.selectedFoods);
          recalculate();
        }
      };

      row.querySelector(".nx-step-dec").addEventListener("click", () => {
        const step = ["g", "ml"].includes(state.selectedFoods[idx].unit_type) ? 25 : 0.5;
        updateQty(Math.max(step, Number(state.selectedFoods[idx].quantity) - step));
      });
      row.querySelector(".nx-step-inc").addEventListener("click", () => {
        const step = ["g", "ml"].includes(state.selectedFoods[idx].unit_type) ? 25 : 0.5;
        updateQty(Number(state.selectedFoods[idx].quantity) + step);
      });
      qtyIn.addEventListener("input", () => updateQty(parseFloat(qtyIn.value)));
      unitSel.addEventListener("change", () => {
        state.selectedFoods[idx].unit_type = unitSel.value;
        if (!["g", "ml"].includes(unitSel.value) && state.selectedFoods[idx].quantity >= 25) {
          state.selectedFoods[idx].quantity = 1;
          qtyIn.value = "1";
        }
        nxSaveLocal(state.selectedFoods);
        recalculate();
      });
      row.querySelector(".nx-rm-btn").addEventListener("click", () => {
        state.selectedFoods.splice(idx, 1);
        nxSaveLocal(state.selectedFoods);
        renderSelected();
        recalculate();
      });
    });
  };

  const recalculate = async () => {
    if (!state.selectedFoods.length) return;
    const res = await fetch("/api/explorer/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        items: state.selectedFoods,
        age: document.getElementById("nxProfAge").value,
        sex: document.getElementById("nxProfSex").value,
        activity_level: document.getElementById("nxProfAct").value,
      }),
    });
    const data = await res.json();
    if (!data.ok) return;

    const bySlug = Object.fromEntries(data.nutrients.map((n) => [n.slug, n]));
    const fmt = (s) => (bySlug[s]?.amount !== null ? `${bySlug[s].amount} ${bySlug[s].unit}` : "Not Available");

    document.getElementById("nxTotKcal").textContent = fmt("energy-kcal");
    document.getElementById("nxTotProt").textContent = fmt("protein");
    document.getElementById("nxTotCarb").textContent = fmt("carbohydrates");
    document.getElementById("nxTotFatFib").textContent = `${fmt("total-fat")} / ${fmt("dietary-fibre")}`;

    document.getElementById("nxMeetCnt").textContent = data.status.meeting.length;
    document.getElementById("nxBelowCnt").textContent = data.status.below.length;
    document.getElementById("nxAboveCnt").textContent = data.status.above.length;

    const miniList = (arr, mode) =>
      arr.length
        ? arr
            .slice(0, 6)
            .map((n) => {
              const tag = mode === "above" && n.exceeds_upper_limit ? " (Exceeds UL)" : "";
              return `<div style="display:flex;justify-content:space-between;padding:0.25rem 0;border-bottom:1px solid var(--border-subtle);"><span>${nxEsc(n.name)}${tag}</span><strong>${n.pct ?? 0}%</strong></div>`;
            })
            .join("")
        : "<span style='color:var(--text-muted);'>None</span>";

    document.getElementById("nxMeetList").innerHTML = miniList(data.status.meeting, "meet");
    document.getElementById("nxBelowList").innerHTML = miniList(data.status.below, "below");
    document.getElementById("nxAboveList").innerHTML = miniList(data.status.above, "above");

    document.getElementById("nxSuggestionsGrid").innerHTML = data.suggestions
      .map(
        (s) => `
        <div class="saas-card" style="padding:0.85rem;">
          <span class="saas-pill">Boosts ${nxEsc(s.target_nutrient)}</span>
          <strong style="display:block;font-size:0.88rem;margin:0.35rem 0 0.2rem;">${nxEsc(s.food_name)}</strong>
          <small style="color:var(--text-muted);display:block;margin-bottom:0.5rem;">${s.amount_per_100g} ${s.unit}/100g</small>
          <button type="button" class="btn btn-primary btn-sm nx-add-sug" data-id="${s.food_id}" data-name="${nxEsc(s.food_name)}">+ Add 100g</button>
        </div>`
      )
      .join("");

    document.querySelectorAll(".nx-add-sug").forEach((b) => {
      b.addEventListener("click", () => {
        const fid = parseInt(b.dataset.id, 10);
        const ex = state.selectedFoods.find((x) => x.food_id === fid);
        if (ex) ex.quantity += 100;
        else state.selectedFoods.push({ food_id: fid, name: b.dataset.name, quantity: 100, unit_type: "g" });
        nxSaveLocal(state.selectedFoods);
        renderSelected();
        recalculate();
      });
    });

    document.getElementById("nxFullBreakdown").innerHTML = data.nutrients
      .map(
        (n) => `
        <div class="nutrient-box" style="padding:0.6rem 0.75rem;">
          <small style="color:var(--text-muted);display:block;">${nxEsc(n.category_name)}</small>
          <strong style="font-size:0.82rem;">${nxEsc(n.name)}:</strong>
          <span style="font-size:0.82rem;">${n.amount !== null ? `${n.amount} ${n.unit}` : "Not Available"} ${n.pct !== null ? `(${n.pct}%)` : ""}</span>
        </div>`
      )
      .join("");
  };

  // Wiring Controls
  nutSearch.addEventListener("input", () => {
    const q = nutSearch.value.trim().toLowerCase();
    document.querySelectorAll(".nx-check-item").forEach((el) => {
      el.style.display = !q || el.dataset.nutName.includes(q) ? "block" : "none";
    });
    if (q) document.querySelectorAll(".nx-accordion").forEach((d) => (d.open = true));
  });

  catPills.forEach((p) => {
    p.addEventListener("click", () => {
      catPills.forEach((x) => x.classList.remove("active"));
      p.classList.add("active");
      const c = p.dataset.cat;
      document.querySelectorAll(".nx-accordion").forEach((d) => {
        d.style.display = c === "all" || d.dataset.catGroup === c ? "block" : "none";
        if (c !== "all" && d.dataset.catGroup === c) d.open = true;
      });
    });
  });

  selectAllBtn.addEventListener("click", () => {
    nutCheckboxes.forEach((c) => {
      if (c.closest(".nx-check-item").style.display !== "none") c.checked = true;
    });
    state.page = 1;
    renderNutrientChips();
    fetchFoods();
  });

  clearNutBtn.addEventListener("click", () => {
    nutCheckboxes.forEach((c) => (c.checked = false));
    state.page = 1;
    renderNutrientChips();
    fetchFoods();
  });

  nutCheckboxes.forEach((c) =>
    c.addEventListener("change", () => {
      state.page = 1;
      renderNutrientChips();
      fetchFoods();
    })
  );

  matchRadios.forEach((r) =>
    r.addEventListener("change", () => {
      state.page = 1;
      fetchFoods();
    })
  );

  foodSearch.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.page = 1;
      fetchFoods();
    }, 260);
  });

  [catSelect, dietSelect, originSelect, prepSelect, presetSelect, sortSelect, minAmountInput, minKcalInput, maxKcalInput].forEach((el) =>
    el.addEventListener("change", () => {
      state.page = 1;
      fetchFoods();
    })
  );

  [document.getElementById("nxProfAge"), document.getElementById("nxProfSex"), document.getElementById("nxProfAct")].forEach((el) =>
    el.addEventListener("change", recalculate)
  );

  resetBtn.addEventListener("click", () => {
    foodSearch.value = "";
    catSelect.value = "all";
    dietSelect.value = "all";
    originSelect.value = "all";
    prepSelect.value = "all";
    presetSelect.value = "";
    minKcalInput.value = "";
    maxKcalInput.value = "";
    minAmountInput.value = "0";
    nutCheckboxes.forEach((c) => (c.checked = false));
    state.page = 1;
    renderNutrientChips();
    fetchFoods();
  });

  prevBtn.addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      fetchFoods();
    }
  });
  nextBtn.addEventListener("click", () => {
    if (state.page < state.totalPages) {
      state.page += 1;
      fetchFoods();
    }
  });

  compareBtn.addEventListener("click", async () => {
    const ids = Array.from(state.compareIds).join(",");
    const res = await fetch(`/api/explorer/compare?ids=${ids}`);
    const data = await res.json();
    if (!data.ok || !data.foods.length) return;

    const cols = data.foods.map((f) => `<th>${nxEsc(f.name)}</th>`).join("");
    const rows = data.rows
      .map((r) => {
        const cells = data.foods
          .map((f) => {
            const v = r.values[String(f.id)];
            return `<td>${v !== null && v !== undefined ? `${v} ${r.unit}` : "<span style='color:var(--text-muted);'>Not Available</span>"}</td>`;
          })
          .join("");
        return `<tr><td><strong>${nxEsc(r.name)}</strong></td>${cells}</tr>`;
      })
      .join("");
    compareTableWrap.innerHTML = `<table><thead><tr><th>Nutrient (per 100g)</th>${cols}</tr></thead><tbody>${rows}</tbody></table>`;
    comparePanel.style.display = "block";

    if (typeof window.Chart !== "undefined") {
      const chartSlugs = ["protein", "carbohydrates", "total-fat", "dietary-fibre"];
      const chartRows = data.rows.filter((r) => chartSlugs.includes(r.slug));
      const colors = ["#064E3B", "#059669", "#34D399", "#F59E0B", "#64748B"];
      if (compareChart) compareChart.destroy();
      compareChart = new window.Chart(document.getElementById("nxCompareChart"), {
        type: "bar",
        data: {
          labels: chartRows.map((r) => `${r.name} (${r.unit})`),
          datasets: data.foods.map((f, i) => ({
            label: f.name.slice(0, 22),
            data: chartRows.map((r) => r.values[String(f.id)] || 0),
            backgroundColor: colors[i % colors.length],
            borderRadius: 5,
          })),
        },
        options: { responsive: true, maintainAspectRatio: false },
      });
    }
    comparePanel.scrollIntoView({ behavior: "smooth" });
  });

  clearCompareBtn.addEventListener("click", () => {
    state.compareIds.clear();
    compareCount.textContent = "0";
    compareBtn.disabled = true;
    comparePanel.style.display = "none";
    document.querySelectorAll(".nx-cmp-cb").forEach((c) => (c.checked = false));
  });

  clearSelectedBtn.addEventListener("click", () => {
    state.selectedFoods = [];
    nxSaveLocal([]);
    renderSelected();
  });

  saveTrackerBtn.addEventListener("click", async () => {
    if (!state.selectedFoods.length) return;
    if (!window.NX_LOGGED_IN) {
      window.location.href = "/login?next=/explore-nutrition";
      return;
    }
    const orig = saveTrackerBtn.innerHTML;
    saveTrackerBtn.disabled = true;
    saveTrackerBtn.textContent = "Saving...";
    try {
      const res = await fetch("/api/explorer/save-to-tracker", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items: state.selectedFoods,
          meal_type: document.getElementById("nxSaveMealType").value,
          date: window.NX_TODAY,
        }),
      });
      const data = await res.json();
      if (data.ok) {
        saveTrackerBtn.textContent = `Saved (${data.saved_count})!`;
        setTimeout(() => {
          saveTrackerBtn.innerHTML = orig;
          if (window.lucide) window.lucide.createIcons();
        }, 1800);
      }
    } finally {
      saveTrackerBtn.disabled = false;
    }
  });

  renderSelected();
  if (state.selectedFoods.length) recalculate();
  fetchFoods();
}
