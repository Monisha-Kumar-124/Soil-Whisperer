/* Soil Whisperer client-side helpers */
(function () {
  "use strict";

  const sidebar = document.getElementById("swSidebar");
  const toggleBtn = document.getElementById("swSidebarToggle");
  const overlay = document.getElementById("swOverlay");
  const STORAGE_KEY = "sw_sidebar_collapsed";

  function isMobile() {
    return window.innerWidth < 992;
  }

  if (sidebar && !isMobile() && localStorage.getItem(STORAGE_KEY) === "1") {
    sidebar.classList.add("collapsed");
  }

  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", function () {
      if (isMobile()) {
        sidebar.classList.toggle("mobile-open");
        if (overlay) overlay.classList.toggle("show");
      } else {
        sidebar.classList.toggle("collapsed");
        localStorage.setItem(STORAGE_KEY, sidebar.classList.contains("collapsed") ? "1" : "0");
      }
    });
  }

  if (overlay && sidebar) {
    overlay.addEventListener("click", function () {
      sidebar.classList.remove("mobile-open");
      overlay.classList.remove("show");
    });
  }

  // Loading indicator on submit forms tagged data-loading-form
  document.querySelectorAll("form[data-loading-form]").forEach(function (form) {
    form.addEventListener("submit", function () {
      if (!form.checkValidity()) return;
      const btn = form.querySelector('button[type="submit"]');
      if (btn && !btn.disabled) {
        btn.disabled = true;
        const label = btn.getAttribute("data-loading-label") || "Processing...";
        btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status"></span>${label}`;
      }
    });
  });

  // Auto-dismiss success/info flash alerts after 6 seconds
  document.querySelectorAll(".alert[data-auto-dismiss]").forEach(function (el) {
    setTimeout(function () {
      try {
        const bsAlert = bootstrap.Alert.getOrCreateInstance(el);
        bsAlert.close();
      } catch (_err) {
        el.remove();
      }
    }, 6000);
  });

  // Mark individual notification read via AJAX (with CSRF header)
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

  document.querySelectorAll("[data-mark-read-url]").forEach(function (btn) {
    btn.addEventListener("click", function (ev) {
      ev.preventDefault();
      const url = btn.getAttribute("data-mark-read-url");
      fetch(url, {
        method: "POST",
        headers: {
          "X-CSRFToken": csrfToken,
          "Content-Type": "application/json",
        },
      })
        .then(function (r) {
          if (r.ok) {
            const row = btn.closest(".sw-notif-item");
            if (row) row.classList.remove("bg-light", "fw-semibold");
            btn.remove();
            const badge = document.getElementById("swUnreadBadge");
            if (badge) {
              const cur = Math.max(0, (parseInt(badge.textContent, 10) || 1) - 1);
              badge.textContent = String(cur);
              if (cur === 0) badge.classList.add("d-none");
            }
          }
        })
        .catch(function () {});
    });
  });

  // Optional "Auto-fill Live Weather" button on Smart Irrigation page
  const wxBtn = document.getElementById("swFillWeatherBtn");
  if (wxBtn) {
    wxBtn.addEventListener("click", function () {
      const statusEl = document.getElementById("swWeatherFillStatus");
      wxBtn.disabled = true;
      if (statusEl) statusEl.textContent = "Fetching live weather...";
      fetch(wxBtn.getAttribute("data-weather-url"))
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (!data.available) {
            if (statusEl) {
              statusEl.className = "small text-danger ms-2";
              statusEl.textContent = data.error || "Weather unavailable.";
            }
            return;
          }
          const tEl = document.getElementById("temperature");
          const hEl = document.getElementById("humidity");
          const rEl = document.getElementById("rainfall");
          const srcEl = document.getElementById("weather_source");
          if (tEl) tEl.value = data.temperature;
          if (hEl) hEl.value = data.humidity;
          if (rEl) rEl.value = data.rainfall;
          if (srcEl) srcEl.value = `${data.source} (${data.fetched_at})`;
          if (statusEl) {
            statusEl.className = "small text-success ms-2";
            statusEl.textContent = `Loaded from ${data.source} (${data.location})`;
          }
        })
        .catch(function () {
          if (statusEl) {
            statusEl.className = "small text-danger ms-2";
            statusEl.textContent = "Unable to reach weather endpoint.";
          }
        })
        .finally(function () {
          wxBtn.disabled = false;
        });
    });
  }
})();
