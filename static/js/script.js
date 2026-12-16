/* ==========================================================================
   NutriAware – Interactive Frontend Controller
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }

  initMobileDrawer();
  initSidebarAndHeader();
  initNavbarScroll();
  initScrollAnimations();
  initLogoutModal();
  initFlashAlerts();
  initDailyTipRotator();
  initNutritionModule();
  initFoodGuideFilter();
  initDietPlanner();
  initWaterWidgets();
  initTrackerQuickChips();
  initQuizRunner();
  initProgressCharts();
  initDashboardCharts();
});

/* --------------------------------------------------------------------------
   0. SaaS Sidebar Toggle, Profile Dropdown & Ctrl+K Search Shortcut
   -------------------------------------------------------------------------- */
function initSidebarAndHeader() {
  const sidebarBtn = document.getElementById("sidebarToggleBtn");
  const backdrop = document.getElementById("sidebarBackdrop");

  if (sidebarBtn) {
    if (window.innerWidth <= 1024) {
      sidebarBtn.setAttribute("aria-expanded", "false");
    } else if (localStorage.getItem("nutriaware_sidebar") === "collapsed") {
      document.body.classList.add("sidebar-collapsed");
      sidebarBtn.setAttribute("aria-expanded", "false");
    }

    sidebarBtn.addEventListener("click", () => {
      if (window.innerWidth <= 1024) {
        const open = document.body.classList.toggle("sidebar-mobile-open");
        sidebarBtn.setAttribute("aria-expanded", String(open));
      } else {
        const collapsed = document.body.classList.toggle("sidebar-collapsed");
        sidebarBtn.setAttribute("aria-expanded", String(!collapsed));
        localStorage.setItem("nutriaware_sidebar", collapsed ? "collapsed" : "expanded");
      }
    });
  }

  if (backdrop) {
    backdrop.addEventListener("click", () => {
      document.body.classList.remove("sidebar-mobile-open");
      if (sidebarBtn) sidebarBtn.setAttribute("aria-expanded", "false");
    });
  }

  const moreBtn = document.getElementById("moreNavBtn");
  const moreDrop = document.getElementById("moreNavDropdown");
  const profileBtn = document.getElementById("profileMenuBtn");
  const profileDrop = document.getElementById("profileDropdown");

  const closeAllMenus = () => {
    if (moreDrop && moreBtn) {
      moreDrop.hidden = true;
      moreBtn.setAttribute("aria-expanded", "false");
    }
    if (profileDrop && profileBtn) {
      profileDrop.hidden = true;
      profileBtn.setAttribute("aria-expanded", "false");
    }
  };

  if (moreBtn && moreDrop) {
    moreBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = moreDrop.hidden;
      closeAllMenus();
      moreDrop.hidden = !willOpen;
      moreBtn.setAttribute("aria-expanded", String(willOpen));
    });
  }

  if (profileBtn && profileDrop) {
    profileBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = profileDrop.hidden;
      closeAllMenus();
      profileDrop.hidden = !willOpen;
      profileBtn.setAttribute("aria-expanded", String(willOpen));
    });
  }

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".profile-menu-wrap") && !e.target.closest(".more-nav-wrap")) {
      closeAllMenus();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeAllMenus();
      document.body.classList.remove("sidebar-mobile-open");
    }
  });

  // Format date badge cleanly as "16 Dec 2026"
  const datePill = document.getElementById("headerDateText");
  if (datePill && datePill.dataset.iso) {
    const parts = datePill.dataset.iso.split("-");
    if (parts.length === 3) {
      const dt = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
      const span = datePill.querySelector("span");
      if (span && !Number.isNaN(dt.getTime())) {
        span.textContent = dt.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
      }
    }
  }

  const searchInput = document.getElementById("headerSearchInput");
  if (searchInput) {
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInput.focus();
      }
    });
  }
}

/* --------------------------------------------------------------------------
   1. Mobile Drawer Navigation
   -------------------------------------------------------------------------- */
function initMobileDrawer() {
  const openBtn = document.getElementById("mobileMenuBtn");
  const closeBtn = document.getElementById("mobileCloseBtn");
  const drawer = document.getElementById("mobileDrawer");
  const backdrop = document.getElementById("drawerBackdrop");

  if (!openBtn || !drawer) return;

  const openDrawer = () => {
    drawer.classList.add("open");
    drawer.setAttribute("aria-hidden", "false");
    openBtn.setAttribute("aria-expanded", "true");
  };
  const closeDrawer = () => {
    drawer.classList.remove("open");
    drawer.setAttribute("aria-hidden", "true");
    openBtn.setAttribute("aria-expanded", "false");
  };

  openBtn.addEventListener("click", openDrawer);
  if (closeBtn) closeBtn.addEventListener("click", closeDrawer);
  if (backdrop) backdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });
}

/* --------------------------------------------------------------------------
   1B. Sticky Navbar Scroll Shadow & Lightweight Scroll Animations
   -------------------------------------------------------------------------- */
function initNavbarScroll() {
  const navbar = document.getElementById("siteNavbar");
  if (!navbar) return;

  const updateNav = () => {
    navbar.classList.toggle("scrolled", window.scrollY > 16);
  };
  updateNav();
  window.addEventListener("scroll", updateNav, { passive: true });
}

function initScrollAnimations() {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const revealEls = document.querySelectorAll("[data-reveal]");

  // Apply staggered transition delays inside [data-stagger] containers
  document.querySelectorAll("[data-stagger]").forEach((group) => {
    const step = parseInt(group.dataset.stagger || "70", 10);
    const items = group.querySelectorAll("[data-reveal]");
    items.forEach((el, idx) => {
      const delay = Math.min(idx * step, 420);
      el.style.setProperty("--reveal-delay", `${delay}ms`);
    });
  });

  if (reducedMotion || !("IntersectionObserver" in window)) {
    revealEls.forEach((el) => el.classList.add("is-visible"));
    return;
  }

  const observer = new IntersectionObserver(
    (entries, obs) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          obs.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.1, rootMargin: "0px 0px -36px 0px" }
  );

  revealEls.forEach((el) => {
    const rect = el.getBoundingClientRect();
    if (rect.top < window.innerHeight * 0.92) {
      el.classList.add("is-visible");
    } else {
      observer.observe(el);
    }
  });

  // Gentle GPU parallax movement for [data-parallax] images
  const parallaxEls = Array.from(document.querySelectorAll("[data-parallax]"));
  if (!parallaxEls.length) return;

  let ticking = false;
  const updateParallax = () => {
    ticking = false;
    const vh = window.innerHeight || 800;
    parallaxEls.forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (rect.bottom < 0 || rect.top > vh) return;
      const speed = parseFloat(el.dataset.parallax || "0.08");
      const centerOffset = rect.top + rect.height / 2 - vh / 2;
      const translateY = Math.max(-22, Math.min(22, -centerOffset * speed));
      el.style.transform = `translate3d(0, ${translateY.toFixed(1)}px, 0)`;
    });
  };

  window.addEventListener(
    "scroll",
    () => {
      if (!ticking) {
        window.requestAnimationFrame(updateParallax);
        ticking = true;
      }
    },
    { passive: true }
  );
}

/* --------------------------------------------------------------------------
   2. Logout Confirmation Modal
   -------------------------------------------------------------------------- */
function initLogoutModal() {
  const modal = document.getElementById("logoutModal");
  const cancelBtn = document.getElementById("cancelLogoutBtn");
  const confirmBtn = document.getElementById("confirmLogoutBtn");
  const logoutForm = document.getElementById("logoutForm");
  const triggers = document.querySelectorAll(".logout-trigger");

  if (!modal || !logoutForm) return;

  const openModal = () => {
    modal.hidden = false;
    modal.classList.add("open");
  };

  const closeModal = () => {
    modal.classList.remove("open");
    modal.hidden = true;
  };

  triggers.forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      openModal();
    });
  });

  if (cancelBtn) {
    cancelBtn.addEventListener("click", closeModal);
  }

  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && modal.classList.contains("open")) closeModal();
  });

  if (confirmBtn) {
    confirmBtn.addEventListener("click", () => {
      confirmBtn.disabled = true;
      confirmBtn.innerHTML = '<span class="spinner"></span> Logging out...';
      logoutForm.submit();
    });
  }
}

/* --------------------------------------------------------------------------
   3. Flash Alerts
   -------------------------------------------------------------------------- */
function initFlashAlerts() {
  document.querySelectorAll(".alert-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      const alertEl = btn.closest(".alert");
      if (alertEl) alertEl.remove();
    });
  });
}

/* --------------------------------------------------------------------------
   4. Daily Rotating Nutrition Tip
   -------------------------------------------------------------------------- */
function initDailyTipRotator() {
  const nextTipBtn = document.getElementById("nextTipBtn");
  if (!nextTipBtn) return;

  let offset = 0;
  nextTipBtn.addEventListener("click", async () => {
    offset += 1;
    const origHtml = nextTipBtn.innerHTML;
    nextTipBtn.disabled = true;
    nextTipBtn.innerHTML = '<span class="spinner"></span> Loading...';

    try {
      const res = await fetch(`/api/daily-tip?offset=${offset}`);
      const data = await res.json();
      if (data && data.tip) {
        const tagEl = document.getElementById("dailyTipTag");
        const titleEl = document.getElementById("dailyTipTitle");
        const textEl = document.getElementById("dailyTipText");
        if (tagEl) tagEl.textContent = data.tip.tag;
        if (titleEl) titleEl.textContent = `Daily Health Tip: ${data.tip.title}`;
        if (textEl) textEl.textContent = data.tip.tip;
      }
    } catch (err) {
      console.error("Failed to fetch tip:", err);
    } finally {
      nextTipBtn.disabled = false;
      nextTipBtn.innerHTML = origHtml;
      if (window.lucide) window.lucide.createIcons();
    }
  });
}

/* --------------------------------------------------------------------------
   5. Nutrition Education Module (Toggle Progress & Filter)
   -------------------------------------------------------------------------- */
function initNutritionModule() {
  const toggleButtons = document.querySelectorAll(".toggle-nutrient-btn");
  toggleButtons.forEach((btn) => {
    btn.addEventListener("click", async () => {
      const slug = btn.dataset.slug;
      const origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span> Saving...';

      try {
        const res = await fetch("/nutrition/toggle", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
          },
          body: JSON.stringify({ nutrient_slug: slug }),
        });

        if (res.status === 401 || res.redirected) {
          window.location.href = "/login";
          return;
        }

        const data = await res.json();
        if (data.ok) {
          if (data.completed) {
            btn.classList.remove("btn-outline");
            btn.classList.add("btn-secondary");
            btn.innerHTML = '<i data-lucide="check-circle-2"></i> Learned';
          } else {
            btn.classList.remove("btn-secondary");
            btn.classList.add("btn-outline");
            btn.innerHTML = '<i data-lucide="bookmark-check"></i> Mark as Learned';
          }

          const countEl = document.getElementById("learnedCountText");
          const barEl = document.getElementById("learnedProgressBar");
          if (countEl) {
            countEl.textContent = `${data.completed_count} of ${data.total_nutrients} topics completed (${data.percentage}%)`;
          }
          if (barEl) {
            barEl.style.width = `${data.percentage}%`;
          }
          if (window.lucide) window.lucide.createIcons();
        } else {
          btn.innerHTML = origHtml;
        }
      } catch (err) {
        console.error(err);
        btn.innerHTML = origHtml;
      } finally {
        btn.disabled = false;
      }
    });
  });

  // Live search on nutrition cards if present
  const nutritionSearch = document.getElementById("nutritionLiveSearch");
  const nutrientCards = document.querySelectorAll(".nutrient-item-card");
  const emptyBox = document.getElementById("nutritionEmptyState");
  if (nutritionSearch && nutrientCards.length) {
    nutritionSearch.addEventListener("input", () => {
      const q = nutritionSearch.value.trim().toLowerCase();
      let visibleCount = 0;
      nutrientCards.forEach((card) => {
        const text = card.dataset.search || "";
        const match = !q || text.includes(q);
        card.style.display = match ? "" : "none";
        if (match) {
          card.classList.add("is-visible");
          visibleCount += 1;
        }
      });
      if (emptyBox) emptyBox.style.display = visibleCount === 0 ? "block" : "none";
    });
  }
}

/* --------------------------------------------------------------------------
   6. Healthy Food Guide Live Search & Category Filters
   -------------------------------------------------------------------------- */
function initFoodGuideFilter() {
  const searchInput = document.getElementById("foodSearchInput");
  const filterButtons = document.querySelectorAll(".food-filter-pill");
  const foodCards = document.querySelectorAll(".food-item-card");
  const emptyState = document.getElementById("foodEmptyState");
  const countBadge = document.getElementById("foodCountBadge");
  const resetBtn = document.getElementById("resetFoodFiltersBtn");

  if (!foodCards.length) return;

  let activeCategory = document.querySelector(".food-filter-pill.active")?.dataset.category || "All";

  const applyFilters = () => {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visible = 0;

    foodCards.forEach((card) => {
      const cat = card.dataset.category || "";
      const hay = card.dataset.search || "";
      const catMatch = activeCategory === "All" || cat === activeCategory;
      const textMatch = !q || hay.includes(q);
      const show = catMatch && textMatch;
      card.style.display = show ? "" : "none";
      if (show) {
        card.classList.add("is-visible");
        visible += 1;
      }
    });

    if (countBadge) {
      countBadge.textContent = `Showing ${visible} healthy food${visible === 1 ? "" : "s"}`;
    }
    if (emptyState) {
      emptyState.style.display = visible === 0 ? "block" : "none";
    }
  };

  filterButtons.forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      filterButtons.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeCategory = btn.dataset.category || "All";
      applyFilters();
    });
  });

  if (searchInput) {
    searchInput.addEventListener("input", applyFilters);
  }

  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      if (searchInput) searchInput.value = "";
      activeCategory = "All";
      filterButtons.forEach((b) => b.classList.toggle("active", b.dataset.category === "All"));
      applyFilters();
    });
  }
}

/* --------------------------------------------------------------------------
   7. Balanced Diet Planner (Tabs & Interactive Plan Generator)
   -------------------------------------------------------------------------- */
function initDietPlanner() {
  const slotTabs = document.querySelectorAll(".slot-tab-btn");
  const slotPanels = document.querySelectorAll(".slot-panel");

  if (slotTabs.length) {
    slotTabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        const target = tab.dataset.slot;
        slotTabs.forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        slotPanels.forEach((p) => {
          p.style.display = p.dataset.slot === target ? "grid" : "none";
        });
      });
    });
  }

  const plannerForm = document.getElementById("dietGeneratorForm");
  const submitBtn = document.getElementById("generatePlanBtn");
  const resultContainer = document.getElementById("generatedPlanContainer");

  if (plannerForm && submitBtn && resultContainer) {
    plannerForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const origHtml = submitBtn.innerHTML;
      submitBtn.disabled = true;
      submitBtn.innerHTML = '<span class="spinner"></span> Building Plan...';

      const formData = new FormData(plannerForm);
      const payload = {
        preference: formData.get("preference"),
        style: formData.get("style"),
        goal: formData.get("goal"),
      };

      try {
        const res = await fetch("/api/generate-meal-plan", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (data.ok && data.plan) {
          renderGeneratedPlan(data.plan, resultContainer);
          if (window.lucide) window.lucide.createIcons();
        }
      } catch (err) {
        console.error("Meal plan generation error:", err);
      } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = origHtml;
      }
    });
  }
}

function renderGeneratedPlan(plan, container) {
  const mealsHtml = plan.meals
    .map(
      (item) => `
      <div class="card">
        <span class="badge mb-1">${escapeHtml(item.slot)}</span>
        <h4>${escapeHtml(item.meal)}</h4>
        <p style="margin-bottom:0; font-size:0.9rem;">${escapeHtml(item.why)}</p>
      </div>
    `
    )
    .join("");

  container.innerHTML = `
    <div class="flex-between mb-2">
      <div>
        <span class="badge">${escapeHtml(plan.preference)}</span>
        <span class="badge badge-warm">${escapeHtml(plan.goal)}</span>
      </div>
      <small style="color: var(--charcoal-500);">${escapeHtml(plan.style)}</small>
    </div>
    <div class="grid grid-2">${mealsHtml}</div>
    <div class="alert alert-info mt-2" style="margin-bottom:0;">
      <span><strong>Campus Tip:</strong> ${escapeHtml(plan.style_tip)}</span>
    </div>
  `;
}

/* --------------------------------------------------------------------------
   8. Water Intake AJAX Buttons (Tracker & Dashboard)
   -------------------------------------------------------------------------- */
function initWaterWidgets() {
  const waterBtns = document.querySelectorAll(".water-ajax-btn");
  if (!waterBtns.length) return;

  waterBtns.forEach((btn) => {
    btn.addEventListener("click", async () => {
      const delta = parseInt(btn.dataset.delta || "250", 10);
      const intakeDate = btn.dataset.date;
      const origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span>';

      try {
        const res = await fetch("/tracker/water/update", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
          },
          body: JSON.stringify({ delta_ml: delta, intake_date: intakeDate }),
        });
        const data = await res.json();
        if (data.ok) {
          document.querySelectorAll(".water-ml-display").forEach((el) => {
            el.textContent = `${data.amount_ml} / ${data.water_goal} ml`;
          });
          document.querySelectorAll(".water-glasses-display").forEach((el) => {
            el.textContent = `${data.glasses} glass${data.glasses === 1 ? "" : "es"} (250 ml each)`;
          });
          document.querySelectorAll(".water-pct-bar").forEach((el) => {
            el.style.width = `${data.water_pct}%`;
          });
          document.querySelectorAll(".water-pct-text").forEach((el) => {
            el.textContent = `${data.water_pct}% of daily goal`;
          });
          document.querySelectorAll(".water-ring-fill").forEach((el) => {
            el.setAttribute("stroke-dasharray", `${data.water_pct}, 100`);
          });
          document.querySelectorAll(".water-ring-pct").forEach((el) => {
            el.textContent = `${data.water_pct}%`;
          });
        }
      } catch (err) {
        console.error("Failed to update water:", err);
      } finally {
        btn.disabled = false;
        btn.innerHTML = origHtml;
        if (window.lucide) window.lucide.createIcons();
      }
    });
  });
}

/* --------------------------------------------------------------------------
   9. Daily Habit Tracker Quick-Add Chips & Delete Confirmation
   -------------------------------------------------------------------------- */
function initTrackerQuickChips() {
  const chips = document.querySelectorAll(".meal-quick-chip");
  const mealTypeField = document.getElementById("mealTypeInput");
  const foodNameField = document.getElementById("foodNameInput");
  const portionField = document.getElementById("portionInput");
  const caloriesField = document.getElementById("caloriesInput");

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      if (mealTypeField) mealTypeField.value = chip.dataset.type || "Breakfast";
      if (foodNameField) foodNameField.value = chip.dataset.food || "";
      if (portionField) portionField.value = chip.dataset.portion || "1 serving";
      if (caloriesField) caloriesField.value = chip.dataset.calories || "250";
      if (foodNameField) foodNameField.focus();
    });
  });
}

/* --------------------------------------------------------------------------
   10. Nutrition Awareness Quiz Controller
   -------------------------------------------------------------------------- */
function initQuizRunner() {
  const quizForm = document.getElementById("quizForm");
  if (!quizForm) return;

  const slides = Array.from(document.querySelectorAll(".quiz-question-slide"));
  const dots = Array.from(document.querySelectorAll(".quiz-dot"));
  const prevBtn = document.getElementById("quizPrevBtn");
  const nextBtn = document.getElementById("quizNextBtn");
  const submitBtn = document.getElementById("quizSubmitBtn");
  const progressBar = document.getElementById("quizProgressBar");
  const counterText = document.getElementById("quizCounterText");
  const answeredText = document.getElementById("quizAnsweredText");
  const warningEl = document.getElementById("quizWarningMsg");

  if (!slides.length) return;

  let currentIndex = 0;

  const updateView = () => {
    slides.forEach((slide, idx) => {
      slide.style.display = idx === currentIndex ? "block" : "none";
    });

    let answeredCount = 0;
    slides.forEach((slide, idx) => {
      const checked = slide.querySelector('input[type="radio"]:checked');
      if (checked) answeredCount += 1;
      if (dots[idx]) {
        dots[idx].classList.toggle("current", idx === currentIndex);
        dots[idx].classList.toggle("answered", Boolean(checked));
      }
    });

    if (prevBtn) prevBtn.disabled = currentIndex === 0;
    if (nextBtn) nextBtn.style.display = currentIndex === slides.length - 1 ? "none" : "inline-flex";
    if (submitBtn) submitBtn.style.display = currentIndex === slides.length - 1 ? "inline-flex" : "inline-flex";

    if (counterText) counterText.textContent = `Question ${currentIndex + 1} of ${slides.length}`;
    if (answeredText) answeredText.textContent = `${answeredCount}/${slides.length} answered`;
    if (progressBar) {
      const pct = Math.round(((currentIndex + 1) / slides.length) * 100);
      progressBar.style.width = `${pct}%`;
    }
  };

  quizForm.addEventListener("change", (e) => {
    if (e.target.matches('input[type="radio"]')) {
      const slide = e.target.closest(".quiz-question-slide");
      if (slide) {
        slide.querySelectorAll(".option-label").forEach((lbl) => lbl.classList.remove("selected"));
        e.target.closest(".option-label")?.classList.add("selected");
      }
      if (warningEl) warningEl.style.display = "none";
      updateView();
    }
  });

  if (prevBtn) {
    prevBtn.addEventListener("click", () => {
      if (currentIndex > 0) {
        currentIndex -= 1;
        updateView();
      }
    });
  }

  if (nextBtn) {
    nextBtn.addEventListener("click", () => {
      if (currentIndex < slides.length - 1) {
        currentIndex += 1;
        updateView();
      }
    });
  }

  dots.forEach((dot, idx) => {
    dot.addEventListener("click", () => {
      currentIndex = idx;
      updateView();
    });
  });

  quizForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const answers = {};
    let missingIdx = -1;

    slides.forEach((slide, idx) => {
      const qid = slide.dataset.qid;
      const checked = slide.querySelector('input[type="radio"]:checked');
      if (checked) {
        answers[qid] = checked.value;
      } else if (missingIdx === -1) {
        missingIdx = idx;
      }
    });

    if (missingIdx !== -1 && !quizForm.dataset.allowPartial) {
      if (warningEl) {
        warningEl.style.display = "flex";
        warningEl.querySelector("span").textContent = `Question ${missingIdx + 1} is unanswered. Please answer all questions or click Submit Quiz again to submit anyway.`;
      }
      currentIndex = missingIdx;
      quizForm.dataset.allowPartial = "true";
      updateView();
      return;
    }

    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.innerHTML = '<span class="spinner"></span> Calculating Score...';
    }

    try {
      const res = await fetch("/quiz/submit", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Requested-With": "XMLHttpRequest",
        },
        body: JSON.stringify({ answers }),
      });
      const data = await res.json();
      if (data.ok && data.redirect_url) {
        window.location.href = data.redirect_url;
      } else {
        quizForm.submit();
      }
    } catch (err) {
      console.error("Quiz submission error:", err);
      quizForm.submit();
    }
  });

  updateView();
}

/* --------------------------------------------------------------------------
   11. Progress & Reports Chart.js Visualizations
   -------------------------------------------------------------------------- */
async function initProgressCharts() {
  const quizCanvas = document.getElementById("quizTrendChart");
  if (!quizCanvas || typeof window.Chart === "undefined") return;

  try {
    const res = await fetch("/api/progress-data");
    const data = await res.json();

    // 1. Quiz Scores Chart
    new window.Chart(quizCanvas, {
      type: "line",
      data: {
        labels: data.quiz.labels.length ? data.quiz.labels : ["No Attempts Yet"],
        datasets: [
          {
            label: "Quiz Score (%)",
            data: data.quiz.percentages.length ? data.quiz.percentages : [0],
            borderColor: "#1b4332",
            backgroundColor: "rgba(82, 183, 136, 0.22)",
            borderWidth: 3,
            fill: true,
            tension: 0.35,
            pointBackgroundColor: "#2d6a4f",
            pointRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, max: 100 } },
      },
    });

    // 2. Daily Water Intake Chart
    const waterCanvas = document.getElementById("waterHistoryChart");
    if (waterCanvas) {
      new window.Chart(waterCanvas, {
        type: "bar",
        data: {
          labels: data.water.labels,
          datasets: [
            {
              label: "Water Intake (ml)",
              data: data.water.amounts,
              backgroundColor: "#52b788",
              borderRadius: 8,
            },
            {
              label: `Goal (${data.water.goal} ml)`,
              data: data.water.labels.map(() => data.water.goal),
              type: "line",
              borderColor: "#e76f51",
              borderDash: [6, 4],
              borderWidth: 2,
              pointRadius: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true } },
        },
      });
    }

    // 3. Meal Type Breakdown Doughnut
    const mealTypeCanvas = document.getElementById("mealTypeChart");
    if (mealTypeCanvas) {
      const byType = data.meals.by_type;
      const values = [byType.Breakfast, byType.Lunch, byType.Snacks, byType.Dinner];
      const hasMeals = values.some((v) => v > 0);
      new window.Chart(mealTypeCanvas, {
        type: "doughnut",
        data: {
          labels: hasMeals ? ["Breakfast", "Lunch", "Snacks", "Dinner"] : ["No Meals Logged"],
          datasets: [
            {
              data: hasMeals ? values : [1],
              backgroundColor: hasMeals
                ? ["#1b4332", "#40916c", "#e9c46a", "#74c69d"]
                : ["#e2ece2"],
              borderWidth: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "64%",
        },
      });
    }

    // 4. Daily Calories Logged Chart
    const calCanvas = document.getElementById("caloriesHistoryChart");
    if (calCanvas) {
      new window.Chart(calCanvas, {
        type: "bar",
        data: {
          labels: data.meals.labels,
          datasets: [
            {
              label: "Logged Calories (kcal)",
              data: data.meals.calories,
              backgroundColor: "#2d6a4f",
              borderRadius: 8,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true } },
        },
      });
    }
  } catch (err) {
    console.error("Failed to render progress charts:", err);
  }
}

/* --------------------------------------------------------------------------
   12. Dashboard SaaS Analytics Charts (Connected to /api/progress-data)
   -------------------------------------------------------------------------- */
async function initDashboardCharts() {
  const waterEl = document.getElementById("dashWaterChart");
  if (!waterEl || typeof window.Chart === "undefined") return;

  try {
    const res = await fetch("/api/progress-data");
    const data = await res.json();

    new window.Chart(waterEl, {
      type: "bar",
      data: {
        labels: data.water.labels,
        datasets: [
          {
            label: "Water (ml)",
            data: data.water.amounts,
            backgroundColor: "#059669",
            borderRadius: 6,
          },
          {
            label: `Goal (${data.water.goal} ml)`,
            data: data.water.labels.map(() => data.water.goal),
            type: "line",
            borderColor: "#F59E0B",
            borderDash: [5, 4],
            borderWidth: 2,
            pointRadius: 0,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            suggestedMax: Math.round((data.water.goal || 2500) * 1.15),
          },
        },
      },
    });

    const calEl = document.getElementById("dashCalorieChart");
    if (calEl) {
      new window.Chart(calEl, {
        type: "line",
        data: {
          labels: data.meals.labels,
          datasets: [
            {
              label: "Calories (kcal)",
              data: data.meals.calories,
              borderColor: "#059669",
              backgroundColor: "rgba(5, 150, 105, 0.12)",
              fill: true,
              tension: 0.35,
              borderWidth: 2.5,
              pointRadius: 3.5,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true } },
        },
      });
    }

    const slotEl = document.getElementById("dashMealSlotChart");
    if (slotEl) {
      const bt = data.meals.by_type;
      const vals = [bt.Breakfast, bt.Lunch, bt.Snacks, bt.Dinner];
      const hasData = vals.some((v) => v > 0);
      new window.Chart(slotEl, {
        type: "doughnut",
        data: {
          labels: hasData ? ["Breakfast", "Lunch", "Snacks", "Dinner"] : ["No Meals Logged"],
          datasets: [
            {
              data: hasData ? vals : [1],
              backgroundColor: hasData ? ["#064E3B", "#059669", "#34D399", "#F59E0B"] : ["#E2E8F0"],
              borderWidth: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "66%",
        },
      });
    }
  } catch (err) {
    console.error("Failed to render dashboard charts:", err);
  }
}

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
