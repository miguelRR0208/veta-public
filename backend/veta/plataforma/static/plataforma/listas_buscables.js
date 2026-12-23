/*
 * Listas buscables en el panel (C-58): cualquier <select> del panel admite escribir para filtrar sus opciones.
 *
 * Usa el Select2 que ya trae Django admin (sin dependencias nuevas). Si la página no cargó jQuery o Select2, los
 * carga aquí; si algo falla, la lista se queda como <select> normal. Para excluir una lista: atributo
 * `data-sin-buscador`. Las listas que se agregan después (renglones de un formset) también se convierten.
 */
(function () {
  "use strict";

  const yo = document.currentScript;
  const URL = {
    jquery: yo.dataset.jquery,
    select2: yo.dataset.select2,
    es: yo.dataset.es,
    css: [yo.dataset.css, yo.dataset.cssAdmin],
  };

  function cargar(src) {
    return new Promise(function (resuelve, rechaza) {
      const e = document.createElement("script");
      e.src = src;
      e.onload = resuelve;
      e.onerror = function () {
        rechaza(new Error("no cargó " + src));
      };
      document.head.appendChild(e);
    });
  }

  function hoja(href) {
    if (!href || document.querySelector('link[href="' + href + '"]')) return;
    const l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = href;
    document.head.appendChild(l);
  }

  // El CSS de Django no le da color a la lista desplegada (Select2 la deja en blanco): se usan las variables del
  // panel para que se lea en modo claro y oscuro.
  const ESTILO = [
    ".select2-container--admin-autocomplete .select2-dropdown {",
    "  background-color: var(--body-bg); color: var(--body-fg); border-color: var(--border-color); }",
    ".select2-container--admin-autocomplete .select2-results__option { color: var(--body-fg); }",
    ".select2-container--admin-autocomplete .select2-results__option[aria-selected=true]:not(",
    "  .select2-results__option--highlighted) { background-color: var(--darkened-bg); color: var(--body-fg); }",
  ].join("\n");

  function estilo() {
    if (document.getElementById("veta-listas-buscables")) return;
    const e = document.createElement("style");
    e.id = "veta-listas-buscables";
    e.textContent = ESTILO;
    document.head.appendChild(e);
  }

  async function asegurar() {
    URL.css.forEach(hoja);
    estilo();
    if (!(window.django && window.django.jQuery)) {
      // jquery.init.js de Django reemplaza window.django completo (borraría django.gettext): se hace a mano.
      await cargar(URL.jquery);
      const $propio = window.jQuery.noConflict(true);
      window.django = window.django || {};
      window.django.jQuery = $propio;
    }
    const $ = window.django.jQuery;
    if (!$.fn.select2) {
      // Select2 y su traducción se registran sobre el jQuery global: se presta el de Django y se devuelve.
      const previo = window.jQuery;
      window.jQuery = $;
      try {
        await cargar(URL.select2);
        await cargar(URL.es);
      } finally {
        window.jQuery = previo;
      }
    }
    return $;
  }

  function aplicable(sel) {
    if (sel.dataset.sinBuscador !== undefined) return false;
    if (sel.classList.contains("admin-autocomplete") || sel.classList.contains("select2-hidden-accessible")) return false;
    if (sel.multiple && (sel.classList.contains("filtered") || sel.closest(".selector"))) return false;
    if (sel.closest(".empty-form") || (sel.name || "").indexOf("__prefix__") !== -1) return false;
    if (sel.closest(".actions")) return false; // acciones del listado: lista corta con su propio script
    return true;
  }

  function aplicar($, raiz) {
    $(raiz)
      .find("select")
      .each(function () {
        if (!aplicable(this)) return;
        const vacia = this.querySelector('option[value=""]');
        $(this).select2({
          // El tema del autocompletado de Django usa las variables de color del panel (claro y oscuro);
          // el tema por omisión de Select2 deja fondo blanco y el texto no se lee en modo oscuro.
          theme: "admin-autocomplete",
          language: "es",
          width: Math.max(this.offsetWidth || 0, 280) + "px",
          dropdownAutoWidth: true,
          placeholder: vacia ? vacia.textContent : undefined,
          allowClear: Boolean(vacia) && !this.required,
        });
      });
  }

  async function iniciar() {
    try {
      const $ = await asegurar();
      aplicar($, document.body);
      // Select2 4.0.13 con jQuery 3.6+ no enfoca el buscador al abrir: se enfoca aquí para escribir de inmediato.
      $(document).on("select2:open", function () {
        const campo = document.querySelector(".select2-container--open .select2-search__field");
        if (campo) campo.focus();
      });
      document.addEventListener("formset:added", function (e) {
        aplicar($, e.target);
      });
    } catch (error) {
      console.warn("Listas buscables: se quedan como listas normales.", error);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
})();
