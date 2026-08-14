import { AcEdCommand as ne, eventBus as H, AcApDocManager as p, AcEdOpenMode as k, AcApAnnotation as se, AcApI18n as v, isLightColorTheme as X, applyUiTheme as ae, ML_UI_MOBILE_MAX_WIDTH as le, isMobileUiLayout as de, AcEdCommandStack as _ } from "@mlightcad/cad-simple-viewer";
import { AcApLayerStore as zt } from "@mlightcad/cad-simple-viewer";
import { AcDbSystemVariables as S, AcDbSysVarManager as O, AcCmColor as y, AcCmColorMethod as ce } from "@mlightcad/data-model";
import { registerSimpleUiPlugin as Rt } from "./cad-simple-ui-plugin-register.js";
const he = "1.5.9", ue = {
  version: he
};
class U {
  /**
   * @param dockPanel - Dock panel hosting the layers tab.
   * @param layersTabId - Tab id registered for the layer list.
   */
  constructor(e, t = "layers") {
    this.dockPanel = e, this.layersTabId = t, this.handleCloseLayerManager = () => {
      this.hide();
    }, H.on("close-layer-manager", this.handleCloseLayerManager);
  }
  /** Opens the dock panel and activates the layers tab. */
  toggleFromCommand() {
    this.dockPanel.hasTab(this.layersTabId) && this.dockPanel.open(this.layersTabId);
  }
  /** Closes the dock panel. */
  hide() {
    this.dockPanel.close();
  }
  /** Refreshes dock panel locale (including tab labels). */
  refreshLocale() {
    this.dockPanel.refreshLocale();
  }
  /** Removes event listeners. */
  destroy() {
    H.off("close-layer-manager", this.handleCloseLayerManager);
  }
}
class me {
  toggleFromCommand() {
    var e;
    (e = this.current) == null || e.toggleFromCommand();
  }
  hide() {
    var e;
    (e = this.current) == null || e.hide();
  }
  refreshLocale() {
    var e;
    (e = this.current) == null || e.refreshLocale();
  }
}
class pe extends ne {
  /**
   * @param actions - Prepare and toggle callbacks wired by the plugin.
   */
  constructor(e) {
    super(), this.actions = e;
  }
  /**
   * Ensures the dock panel is ready, then opens or focuses the layers tab.
   *
   * @param _context - Application context (unused).
   */
  async execute(e) {
    this.actions.prepare(), this.actions.toggle();
  }
}
const be = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M10.4379 15.2979h.002l4.86-4.86-9.722-4.86 4.86 9.72Zm7.562-5.298-3.434 3.434 3.2 3.2-1.132 1.132-3.2-3.2-3.434 3.434-7.6-15.6 15.6 7.6Z"/></svg>', fe = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M15.08 12.8537l.002-.002V5.5897c0-.422-.652-.414-.652 0v3.466c0 .938-1.482.95-1.482 0v-4.83c0-.414-.6381-.414-.6381 0h-.014v4.83c.014.95-1.482.95-1.482 0V3.4437c0-.42-.638-.414-.638 0v5.612c0 .95-1.494.95-1.494 0V4.2317c0-.408-.64-.42-.64 0v6.756c0 .802-1.094 1.088-1.494.388-.26-.446-.518-.892-.776-1.338-.338-.482-1.1-.15-.794.38.326.566.652 1.132.978 1.698.006.012.014.026.02.04.552.946 1.106 1.89 1.658 2.834.19.3.422.578.666.802h-.006c.672.61 1.528.964 2.418 1.052.888.06 1.7921-.124 2.5601-.612.3-.19.572-.416.816-.68.326-.368.57-.776.734-1.204.176-.482.258-.97.258-1.494Zm-.91-8.608-.004-.002c.958-.38 2.058.244 2.058 1.346v7.266c0 .652-.108 1.29-.332 1.894-.216.564-.53 1.114-.964 1.576-.318.34-.666.632-1.046.884-.978.612-2.1461.862-3.2601.774-1.128-.102-2.228-.564-3.098-1.352-.326-.292-.612-.646-.87-1.034-.558-.96-1.114-1.92-1.672-2.88l-.012-.028c-.326-.568-.652-1.138-.978-1.706-.59-1.018.068-2.186 1.156-2.336.536-.074 1.126.116 1.562.72.026.028.04.062.054.096.04.074.082.146.122.218V4.2337c0-1.176 1.244-1.788 2.202-1.278.42-1.278 2.378-1.264 2.792-.014.9721-.51 2.2221.102 2.2221 1.284v.06c.022-.014.046-.026.068-.04Z"/></svg>', ge = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M9.3333 14.125 5.875 10.6667V14.125H9.3333Zm4.7917-3.4583-3.4583 3.4583H14.125V10.6667ZM10.6667 5.875 14.125 9.3333V5.875H10.6667ZM5.875 9.3333 9.3333 5.875H5.875V9.3333Zm9.2083 5.475c1.2333-1.3 1.9083-3.0333 1.9083-4.825-.0083-3.325-2.35-6.1833-5.6083-6.8417C8.125 2.4833 4.85 4.2 3.55 7.2583c-1.3 3.0583-.275 6.6083 2.4583 8.5 2.725 1.8917 6.4167 1.6 8.8167-.6917.0917-.0833.175-.175.2583-.2583Zm1.2583.5917 2.575 2.575c-.3167.3167-.625.625-.9417.9417-.8583-.8583-1.7167-1.7167-2.575-2.575-3.4083 2.9-8.4917 2.5917-11.525-.6917S.9417 7.275 4.1083 4.1083C7.2667.9417 12.3667.8417 15.65 3.875s3.5917 8.1167.6917 11.525Z"/></svg>', xe = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M15.0833 14.8083c1.2333-1.3 1.9083-3.0333 1.9083-4.825-.0083-3.325-2.35-6.1833-5.6083-6.8417C8.125 2.4833 4.85 4.2 3.55 7.2583c-1.3 3.0583-.275 6.6083 2.4583 8.5 2.725 1.8917 6.4167 1.6 8.8167-.6917.0917-.0833.175-.175.2583-.2583Zm1.2583.5917 2.575 2.575c-.3167.3167-.625.625-.9417.9417-.8583-.8583-1.7167-1.7167-2.575-2.575-3.4083 2.9-8.4917 2.5917-11.525-.6917C.8417 12.3667.9417 7.275 4.1083 4.1083 7.2667.9417 12.3667.8417 15.65 3.875s3.5917 8.1167.6917 11.525Zm-3.55-2.6083V7.2083H7.2083v5.5833h5.5833ZM5.875 5.875h8.25v8.25H5.875V5.875Z"/></svg>', ve = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 512 512"><path fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="32" d="m434.8 137.65l-149.36-68.1c-16.19-7.4-42.69-7.4-58.88 0L77.3 137.65c-17.6 8-17.6 21.09 0 29.09l148 67.5c16.89 7.7 44.69 7.7 61.58 0l148-67.5c17.52-8 17.52-21.1-.08-29.09M160 308.52l-82.7 37.11c-17.6 8-17.6 21.1 0 29.1l148 67.5c16.89 7.69 44.69 7.69 61.58 0l148-67.5c17.6-8 17.6-21.1 0-29.1l-79.94-38.47"/><path fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="32" d="m160 204.48l-82.8 37.16c-17.6 8-17.6 21.1 0 29.1l148 67.49c16.89 7.7 44.69 7.7 61.58 0l148-67.49c17.7-8 17.7-21.1.1-29.1L352 204.48"/></svg>', we = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" fill-rule="evenodd" d="M1.5 7h17v6h-17Z M4.25 7h1v2.5h-1Z M7.5 7h.75v1.5H7.5Z M10.25 7h1v2.5h-1Z M13.5 7h.75v1.5H13.5Z M16.25 7h1v2.5h-1Z"/></svg>', ye = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><circle cx="4" cy="15" r="1.6" fill="currentColor"/><circle cx="16" cy="5" r="1.6" fill="currentColor"/><path fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" d="M5.4 13.6 14.6 6.4"/><path fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" d="M3 15h2.8M16 5h-2.8"/></svg>', ke = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.5" d="M4 16a8 8 0 0 1 12-5"/><path fill="currentColor" d="M16 9h2v2h-2z"/></svg>', Ce = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.5" d="M4 6h8v8H4z"/><path fill="currentColor" d="M12 12h4v4h-4z" opacity=".5"/></svg>', Ee = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.5" d="M4 14a8 8 0 0 1 12-8"/></svg>', Me = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" d="M3 13h14"/><path fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" d="M6 11v4M9.5 12v2M13 11v4M16.5 12v2"/><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="M6.5 5.5 13.5 12.5M13.5 5.5 6.5 12.5"/></svg>', Le = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" fill="currentColor"/><rect x="14" y="14" width="7" height="7" fill="none" stroke="currentColor" stroke-width="1"/><path d="M12 4a8 8 0 0 1 7.25 7.25" fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round"/><path d="M20.75 10 L17.25 10 L19 12.5 Z" fill="currentColor"/><path d="M12 20a8 8 0 0 1-8-8" fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round"/><path d="M6 14 L2.5 14 L4 11 Z" fill="currentColor"/></svg>', Pe = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="4" y="6" width="11" height="10" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.5"/><path fill="currentColor" d="M7 14.5 13.5 8l1.5 1.5-6.5 6.5H7v-1.5Z"/><path fill="currentColor" d="M13.2 7.3 15 5.5l1.5 1.5-1.8 1.8-1.5-1.5Z"/></svg>', Te = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.5" d="M4 14c2-4 4-6 8-8 2-1 4 0 4 2"/></svg>', Oe = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="4" y="5" width="12" height="10" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>', Ie = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.5" d="M5 12c0-2 1-4 4-4 1-2 4-2 5 0 2 0 3 2 3 4"/></svg>', Se = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><circle cx="10" cy="10" r="6" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>', Ae = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M10 4C5 4 1.73 7.11 1 10c.73 2.89 4 6 9 6s8.27-3.11 9-6c-.73-2.89-4-6-9-6Zm0 10a4 4 0 1 1 0-8 4 4 0 0 1 0 8Z"/></svg>', Be = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M2 2l16 16M10 6c3.5 0 6.5 2 7.8 4-1 1.6-3 3.4-5.8 4.1M6.2 6.3C3.8 7.4 2.2 9.1 1.2 10c1.3 2.9 5 6 8.8 6 1.2 0 2.3-.3 3.3-.7"/></svg>', De = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><circle cx="10" cy="10" r="4" fill="currentColor"/><path fill="none" stroke="currentColor" stroke-width="1.5" d="M10 2v2M10 16v2M2 10h2M16 10h2M4.2 4.2l1.4 1.4M14.4 14.4l1.4 1.4M4.2 15.8l1.4-1.4M14.4 5.6l1.4-1.4"/></svg>', ze = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M10 3a7 7 0 1 0 0 14 9 9 0 0 1 0-14Z"/></svg>', Ne = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="4" y="7" width="10" height="10" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.5"/><path fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" d="M11 4h5v5"/><path fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" d="M10 5 16 11"/></svg>', Re = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M4 3h12v14H4V3Zm2 2v2h8V5H6Zm0 4v6h8V9H6Z"/></svg>', He = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="currentColor" d="M5 3h7l3 3v11H5V3Zm6 0v3h3"/><text x="6" y="16" fill="currentColor" font-size="5" font-family="Arial">PDF</text></svg>', _e = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.5" d="M4 4h12v12H4z"/><circle cx="8" cy="10" r="2" fill="currentColor"/></svg>', Y = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="3" y="3" width="14" height="14" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.5"/><rect x="15" y="5" width="1.5" height="10" rx=".5" fill="currentColor"/></svg>', J = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="3" y="3" width="14" height="3" rx=".5" fill="currentColor"/><rect x="5" y="8" width="10" height="9" rx="1" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>', Q = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="5" y="3" width="10" height="9" rx="1" fill="none" stroke="currentColor" stroke-width="1.5"/><rect x="3" y="14" width="14" height="3" rx=".5" fill="currentColor"/></svg>', ee = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="3" y="3" width="3" height="14" rx=".5" fill="currentColor"/><rect x="8" y="5" width="9" height="10" rx="1" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>', te = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><rect x="5" y="5" width="9" height="10" rx="1" fill="none" stroke="currentColor" stroke-width="1.5"/><rect x="14" y="3" width="3" height="14" rx=".5" fill="currentColor"/></svg>', Ue = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="M5 5l10 10M15 5 5 15"/></svg>', Ve = '<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="1em" viewBox="0 0 20 20"><circle cx="10" cy="4" r="1.5" fill="currentColor"/><circle cx="10" cy="10" r="1.5" fill="currentColor"/><circle cx="10" cy="16" r="1.5" fill="currentColor"/></svg>', We = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" aria-hidden="true"><path fill="currentColor" d="M10 6.5 5.5 11h9L10 6.5Z"/></svg>', Fe = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" aria-hidden="true"><path fill="currentColor" d="M10 13.5 14.5 9h-9L10 13.5Z"/></svg>', Ze = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" aria-hidden="true"><path fill="currentColor" d="M13.5 10 9 14.5V5.5L13.5 10Z"/></svg>', $e = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" aria-hidden="true"><path fill="currentColor" d="M6.5 10 11 14.5V5.5L6.5 10Z"/></svg>';
function C(r) {
  if (typeof r == "function") return r();
  if (r instanceof HTMLElement) return r.cloneNode(!0);
  const e = document.createElement("span");
  return e.className = "ml-ex-ui-icon", e.innerHTML = r, e;
}
function Ot(r) {
  const e = r.id ?? "toolbar-layout-switcher", t = `layout-${r.currentId}`;
  return {
    id: e,
    label: r.label ?? "Toolbar Layout",
    icon: r.icon ?? Y,
    requiresDocument: !1,
    childIcon: "selected",
    selectedChildId: t,
    children: r.presets.map((o) => ({
      id: `layout-${o.id}`,
      label: o.label,
      action: () => r.onSelect(o.id)
    }))
  };
}
function Ke(r, e) {
  return [
    e,
    { type: "separator", id: "toolbar-layout-switcher-separator" },
    ...r
  ];
}
function Ge(r = {}) {
  var t, o, i, n, s, d, c, a, l, h, u, m, b, f;
  const e = ((t = r.dockPanel) == null ? void 0 : t.enabled) === !0;
  return {
    host: r.host,
    dockPanel: {
      enabled: e,
      defaultOpen: ((o = r.dockPanel) == null ? void 0 : o.defaultOpen) ?? !1,
      defaultSide: ((i = r.dockPanel) == null ? void 0 : i.defaultSide) ?? "left",
      defaultHeight: ((n = r.dockPanel) == null ? void 0 : n.defaultHeight) ?? 240,
      defaultWidth: ((s = r.dockPanel) == null ? void 0 : s.defaultWidth) ?? 280
    },
    toolbar: {
      enabled: ((d = r.toolbar) == null ? void 0 : d.enabled) ?? !0,
      placement: ((c = r.toolbar) == null ? void 0 : c.placement) ?? "right",
      items: ((a = r.toolbar) == null ? void 0 : a.items) ?? "default",
      appendItems: (l = r.toolbar) == null ? void 0 : l.appendItems,
      appendItemsAfter: (h = r.toolbar) == null ? void 0 : h.appendItemsAfter,
      appendItemsBefore: (u = r.toolbar) == null ? void 0 : u.appendItemsBefore,
      collapsible: ((m = r.toolbar) == null ? void 0 : m.collapsible) ?? !1,
      defaultCollapsed: ((b = r.toolbar) == null ? void 0 : b.defaultCollapsed) ?? !1,
      edgeOffset: ((f = r.toolbar) == null ? void 0 : f.edgeOffset) ?? 8
    },
    shouldCreateDockPanel: e
  };
}
function V(r, e) {
  var i;
  if (e)
    return e;
  const t = (i = p.instance.curView) == null ? void 0 : i.container, o = t == null ? void 0 : t.parentElement;
  return o && (o === r || r.contains(o)) ? o : r;
}
const je = [
  "top",
  "bottom",
  "left",
  "right"
], qe = {
  top: J,
  bottom: Q,
  left: ee,
  right: te
}, Xe = {
  top: "toolbar.placementTop",
  bottom: "toolbar.placementBottom",
  left: "toolbar.placementLeft",
  right: "toolbar.placementRight"
};
function Ye(r) {
  return {
    id: "toolbar-placement",
    label: "toolbar.placement",
    icon: Y,
    requiresDocument: !1,
    childIcon: "selected",
    selectedChildId: `placement-${(r == null ? void 0 : r.getPlacement()) ?? "right"}`,
    children: je.map((e) => ({
      id: `placement-${e}`,
      label: Xe[e],
      icon: qe[e],
      requiresDocument: !1,
      action: () => r == null ? void 0 : r.setPlacement(e)
    }))
  };
}
function Je() {
  var i;
  const r = (i = p.instance.curDocument) == null ? void 0 : i.database;
  if (!r) return !0;
  const t = new se(r).getAnnotationLayer(), o = r.tables.layerTable.getAt(t);
  return o ? !o.isOff : !0;
}
function oe(r) {
  const e = () => (r == null ? void 0 : r.getTheme()) ?? "light", t = () => {
    const i = e() === "dark" ? "light" : "dark";
    r == null || r.setTheme(i);
  };
  return [
    {
      id: "select",
      label: "toolbar.select",
      icon: be,
      command: "select"
    },
    {
      id: "pan",
      label: "toolbar.pan",
      icon: fe,
      command: "pan"
    },
    {
      id: "zoom-extent",
      label: "toolbar.zoomExtent",
      icon: ge,
      command: `zoom
all`
    },
    {
      id: "zoom-window",
      label: "toolbar.zoomWindow",
      icon: xe,
      command: `zoom
window`
    },
    {
      id: "layer",
      label: "toolbar.layer",
      icon: ve,
      command: "layer"
    },
    {
      id: "measure",
      label: "toolbar.measure",
      icon: we,
      children: [
        {
          id: "measure-distance",
          label: "toolbar.measureDistance",
          icon: ye,
          command: "measuredistance"
        },
        {
          id: "measure-angle",
          label: "toolbar.measureAngle",
          icon: ke,
          command: "measureangle"
        },
        {
          id: "measure-area",
          label: "toolbar.measureArea",
          icon: Ce,
          command: "measurearea"
        },
        {
          id: "measure-arc",
          label: "toolbar.measureArc",
          icon: Ee,
          command: "measurearc"
        },
        {
          id: "clear-measurements",
          label: "toolbar.clearMeasurements",
          icon: Me,
          command: "clearmeasurements"
        }
      ]
    },
    {
      id: "export",
      label: "toolbar.export",
      icon: Ne,
      children: [
        {
          id: "export-html",
          label: "toolbar.exportHtml",
          icon: Re,
          command: "chtml"
        },
        {
          id: "export-pdf",
          label: "toolbar.exportPdf",
          icon: He,
          command: "cpdf"
        },
        {
          id: "export-svg",
          label: "toolbar.exportSvg",
          icon: _e,
          command: "csvg"
        }
      ]
    },
    {
      id: "annotation",
      label: "toolbar.annotation",
      icon: Pe,
      minOpenMode: k.Review,
      children: [
        {
          id: "rev-freedraw",
          label: "toolbar.revFreehand",
          icon: Te,
          command: "sketch"
        },
        {
          id: "rev-rect",
          label: "toolbar.revRect",
          icon: Oe,
          command: "revrect"
        },
        {
          id: "rev-cloud",
          label: "toolbar.revCloud",
          icon: Ie,
          command: "revcloud"
        },
        {
          id: "rev-circle",
          label: "toolbar.revCircle",
          icon: Se,
          command: "revcircle"
        }
      ]
    },
    {
      id: "rev-vis",
      minOpenMode: k.Review,
      toggle: {
        getValue: Je,
        on: {
          label: "toolbar.showAnnotation",
          icon: Ae,
          command: "revvis"
        },
        off: {
          label: "toolbar.hideAnnotation",
          icon: Be,
          command: "revvis"
        }
      }
    },
    {
      type: "separator",
      id: "sep-settings"
    },
    {
      id: "switch-bg",
      label: "toolbar.switchBg",
      icon: Le,
      command: "switchbg",
      minOpenMode: k.Review
    },
    Ye(r),
    {
      id: "theme",
      requiresDocument: !1,
      toggle: {
        getValue: () => e() === "light",
        on: {
          label: "toolbar.themeLight",
          icon: De,
          action: t
        },
        off: {
          label: "toolbar.themeDark",
          icon: ze,
          action: t
        }
      }
    },
    {
      id: "locale",
      requiresDocument: !1,
      toggle: {
        getValue: () => ((r == null ? void 0 : r.getLocale()) ?? "en") === "en",
        on: {
          label: "toolbar.localeEn",
          icon: '<span style="font-size:10px;font-weight:700;line-height:1">EN</span>',
          action: () => r == null ? void 0 : r.toggleLocale()
        },
        off: {
          label: "toolbar.localeZh",
          icon: '<span style="font-size:10px;font-weight:700;line-height:1">中</span>',
          action: () => r == null ? void 0 : r.toggleLocale()
        }
      }
    }
  ];
}
function g(r) {
  return "type" in r && r.type === "separator";
}
function Qe(r) {
  return "preset" in r && typeof r.preset == "string";
}
function It(r) {
  return { type: "separator", id: r };
}
function St(r) {
  return { preset: r };
}
function A(r, e) {
  return r.some((t) => g(t) ? !1 : t.id === e ? !0 : t.children ? A(t.children, e) : !1);
}
function ie(r, e) {
  var t;
  for (const o of r)
    g(o) || (e.set(o.id, o), (t = o.children) != null && t.length && ie(o.children, e));
}
function B(r, e) {
  return r.flatMap((t) => {
    const o = et(t, e);
    return o ? [o] : [];
  });
}
function et(r, e) {
  var o;
  if (g(r))
    return {
      type: "separator",
      id: r.id ?? `separator-${Math.random().toString(36).slice(2, 9)}`
    };
  if (Qe(r)) {
    const i = e.get(r.preset);
    return i ? re(i) : (console.warn(
      `[cad-simple-ui-plugin] Unknown toolbar preset "${r.preset}".`
    ), null);
  }
  const t = r;
  return (o = t.children) != null && o.length ? {
    ...t,
    children: B(
      t.children,
      e
    )
  } : t;
}
function re(r) {
  var e;
  return (e = r.children) != null && e.length ? {
    ...r,
    children: r.children.map((t) => re(t))
  } : { ...r };
}
function tt(r) {
  const e = /* @__PURE__ */ new Map();
  return ie(oe(r), e), e;
}
function ot(r, e, t) {
  if (!e.length) return r;
  const o = (t == null ? void 0 : t.before) ?? (t == null ? void 0 : t.after);
  if (!o)
    return [...r, ...e];
  const i = r.findIndex((s) => s.id === o);
  if (i === -1)
    return [...r, ...e];
  const n = t != null && t.before ? i : i + 1;
  return [...r.slice(0, n), ...e, ...r.slice(n)];
}
function W(r, e) {
  var n;
  const t = r ?? {}, o = tt(e);
  let i;
  return t.items === "default" || t.items == null ? i = oe(e) : i = B(t.items, o), (n = t.appendItems) != null && n.length && (i = ot(
    i,
    B(t.appendItems, o),
    {
      after: t.appendItemsAfter,
      before: t.appendItemsBefore
    }
  )), i;
}
function it(r, e) {
  return r.minOpenMode == null ? !0 : e >= r.minOpenMode;
}
function F(r) {
  if (g(r) || !r.toggle) return r;
  const t = r.toggle.getValue() ? r.toggle.on : r.toggle.off;
  return {
    ...r,
    ...t,
    id: r.id,
    toggle: r.toggle
  };
}
function rt(r, e) {
  var o;
  if (!((o = r.children) != null && o.length)) return;
  const t = [e, r.selectedChildId].filter(
    (i) => !!i
  );
  for (const i of t) {
    const n = r.children.find((s) => s.id === i);
    if (n) return n;
  }
  return r.children[0];
}
function nt(r, e) {
  var n;
  const t = F(r);
  if (t.childIcon !== "selected" || !((n = t.children) != null && n.length))
    return t;
  const o = rt(t, e);
  if (!o) return t;
  const i = F(o);
  return {
    ...t,
    icon: i.icon ?? t.icon
  };
}
function st(r) {
  return g(r) ? !1 : r.requiresDocument != null ? r.requiresDocument : !!(r.command || r.anchorAction);
}
function at(r) {
  return r.disabled == null ? !1 : typeof r.disabled == "function" ? r.disabled() : r.disabled;
}
function D(r, e) {
  return r.filter(
    (t) => g(t) || it(t, e)
  ).map((t) => {
    var i;
    if (g(t) || !((i = t.children) != null && i.length)) return t;
    const o = D(t.children, e);
    return { ...t, children: o };
  }).filter((t) => g(t) ? !0 : !t.children || t.children.length > 0 || t.command || t.action || t.anchorAction || t.toggle);
}
function Z(r, e) {
  var o;
  if (e)
    return e;
  const t = (o = p.instance.curView) == null ? void 0 : o.container;
  return t && (t === r || r.contains(t)) ? t : r;
}
const lt = "SimpleUiPlugin", dt = {
  ACAD: {
    layer: {
      description: "Opens or closes the layer manager dock panel"
    }
  }
}, ct = {
  ACAD: {
    layer: {
      description: "打开或关闭图层管理器停靠面板"
    }
  }
}, ht = {
  "toolbar.select": "Select",
  "toolbar.pan": "Pan",
  "toolbar.zoomExtent": "Zoom Extents",
  "toolbar.zoomWindow": "Zoom Window",
  "toolbar.layer": "Layer Manager",
  "toolbar.measure": "Measure",
  "toolbar.measureDistance": "Measure Distance",
  "toolbar.measureAngle": "Measure Angle",
  "toolbar.measureArea": "Measure Area",
  "toolbar.measureArc": "Measure Arc Length",
  "toolbar.clearMeasurements": "Clear Measurements",
  "toolbar.switchBg": "Switch Background",
  "toolbar.annotation": "Annotation",
  "toolbar.revFreehand": "Freehand Sketch",
  "toolbar.revRect": "Rectangle Review",
  "toolbar.revCloud": "Revision Cloud",
  "toolbar.revCircle": "Circle Review",
  "toolbar.showAnnotation": "Show Annotations",
  "toolbar.hideAnnotation": "Hide Annotations",
  "toolbar.export": "Export",
  "toolbar.exportHtml": "Export HTML",
  "toolbar.exportPdf": "Export PDF",
  "toolbar.exportSvg": "Export SVG",
  "toolbar.placement": "Toolbar Position",
  "toolbar.placementTop": "Top",
  "toolbar.placementBottom": "Bottom",
  "toolbar.placementLeft": "Left",
  "toolbar.placementRight": "Right",
  "toolbar.themeLight": "Switch to Dark Theme",
  "toolbar.themeDark": "Switch to Light Theme",
  "toolbar.localeEn": "English (switch to Chinese)",
  "toolbar.localeZh": "中文 (switch to English)",
  "toolbar.collapse": "Collapse toolbar",
  "toolbar.expand": "Expand toolbar",
  "layerManager.title": "Layer Manager",
  "layerManager.name": "Name",
  "layerManager.on": "On",
  "layerManager.color": "Color",
  "layerManager.currentLayer": "Current layer",
  "layerManager.zoomToLayer": "Zoomed to layer: {layer}",
  "layerManager.sortByNameAsc": "Sort by name ascending",
  "layerManager.sortByNameDesc": "Sort by name descending",
  "layerManager.sortByNameNone": "Clear name sort",
  "colorPicker.title": "Select Color",
  "colorPicker.index": "Color Index: ",
  "colorPicker.rgb": "RGB: ",
  "colorPicker.input": "Color",
  "colorPicker.inputPlaceholder": "1-255 or #RRGGBB",
  "colorPicker.ok": "OK",
  "colorPicker.cancel": "Cancel",
  "dockPanel.close": "Close panel",
  "dockPanel.dockSide": "Dock side",
  "dockPanel.dockTop": "Dock to top",
  "dockPanel.dockBottom": "Dock to bottom",
  "dockPanel.dockLeft": "Dock to left",
  "dockPanel.dockRight": "Dock to right",
  "dockPanel.moreTabs": "More tabs",
  "dockPanel.tab.layers": "Layers"
}, ut = {
  "toolbar.select": "选择",
  "toolbar.pan": "平移",
  "toolbar.zoomExtent": "缩放至范围",
  "toolbar.zoomWindow": "窗口缩放",
  "toolbar.layer": "图层管理器",
  "toolbar.measure": "测量",
  "toolbar.measureDistance": "测量距离",
  "toolbar.measureAngle": "测量角度",
  "toolbar.measureArea": "测量面积",
  "toolbar.measureArc": "测量弧长",
  "toolbar.clearMeasurements": "清除测量",
  "toolbar.switchBg": "切换背景",
  "toolbar.annotation": "审阅标注",
  "toolbar.revFreehand": "自由手绘",
  "toolbar.revRect": "矩形标注",
  "toolbar.revCloud": "修订云线",
  "toolbar.revCircle": "圆形标注",
  "toolbar.showAnnotation": "显示标注",
  "toolbar.hideAnnotation": "隐藏标注",
  "toolbar.export": "导出",
  "toolbar.exportHtml": "导出 HTML",
  "toolbar.exportPdf": "导出 PDF",
  "toolbar.exportSvg": "导出 SVG",
  "toolbar.placement": "工具栏位置",
  "toolbar.placementTop": "上方",
  "toolbar.placementBottom": "下方",
  "toolbar.placementLeft": "左侧",
  "toolbar.placementRight": "右侧",
  "toolbar.themeLight": "切换为深色主题",
  "toolbar.themeDark": "切换为浅色主题",
  "toolbar.localeEn": "English（切换为中文）",
  "toolbar.localeZh": "中文（切换为 English）",
  "toolbar.collapse": "收起工具栏",
  "toolbar.expand": "展开工具栏",
  "layerManager.title": "图层管理器",
  "layerManager.name": "名称",
  "layerManager.on": "开",
  "layerManager.color": "颜色",
  "layerManager.currentLayer": "当前图层",
  "layerManager.zoomToLayer": "已缩放至图层：{layer}",
  "layerManager.sortByNameAsc": "按名称升序排序",
  "layerManager.sortByNameDesc": "按名称降序排序",
  "layerManager.sortByNameNone": "取消名称排序",
  "colorPicker.title": "选择颜色",
  "colorPicker.index": "颜色索引：",
  "colorPicker.rgb": "RGB：",
  "colorPicker.input": "颜色",
  "colorPicker.inputPlaceholder": "1-255 或 #RRGGBB",
  "colorPicker.ok": "确定",
  "colorPicker.cancel": "取消",
  "dockPanel.close": "关闭面板",
  "dockPanel.dockSide": "停靠位置",
  "dockPanel.dockTop": "停靠在顶部",
  "dockPanel.dockBottom": "停靠在底部",
  "dockPanel.dockLeft": "停靠在左侧",
  "dockPanel.dockRight": "停靠在右侧",
  "dockPanel.moreTabs": "更多标签页",
  "dockPanel.tab.layers": "图层"
}, z = "simpleUi";
let $ = !1;
function K(r) {
  const e = {};
  for (const [t, o] of Object.entries(r)) {
    const i = t.split(".");
    let n = e;
    for (let s = 0; s < i.length - 1; s++) {
      const d = i[s], c = n[d];
      (!c || typeof c == "string") && (n[d] = {}), n = n[d];
    }
    n[i[i.length - 1]] = o;
  }
  return e;
}
function mt() {
  $ || (v.mergeLocaleMessage("en", {
    command: dt,
    [z]: K(ht)
  }), v.mergeLocaleMessage("zh", {
    command: ct,
    [z]: K(ut)
  }), $ = !0);
}
class pt {
  /**
   * Translates a key relative to the `simpleUi` namespace.
   *
   * @param key - Message key without the `simpleUi.` prefix (for example `toolbar.select`).
   * @param params - Optional `{name}` placeholder replacements.
   * @returns Translated string, or the key when no translation exists.
   */
  t(e, t) {
    const o = `${z}.${e}`, i = v.t(o, { fallback: e });
    return t ? Object.keys(t).reduce(
      (n, s) => n.replace(`{${s}}`, t[s]),
      i
    ) : i;
  }
}
function G(r) {
  const e = r.getAttribute("data-ml-ui-theme");
  if (e === "light" || e === "dark") return e;
}
function j(r) {
  const e = O.instance().getVar(
    S.COLORTHEME,
    r
  );
  return X(e) ? "light" : "dark";
}
class bt {
  /**
   * @param host - Element receiving `applyUiTheme` and `data-ml-ui-theme`.
   * @param onThemeChanged - Optional callback after each theme application (e.g. toolbar refresh).
   */
  constructor(e, t) {
    this.host = e, this.onThemeChanged = t, this.handleSysVarChanged = (o) => {
      var n;
      const i = (n = p.instance.curDocument) == null ? void 0 : n.database;
      !i || o.database !== i || o.name.toLowerCase() === S.COLORTHEME.toLowerCase() && this.applyTheme(X(o.newVal) ? "light" : "dark");
    }, this.handleDocumentActivated = (o) => {
      this.applyTheme(j(o.doc.database));
    };
  }
  /** Subscribes to sysvar and document events and performs an initial sync. */
  start() {
    this.syncFromCurrentSource(), O.instance().events.sysVarChanged.addEventListener(
      this.handleSysVarChanged
    ), p.instance.events.documentActivated.addEventListener(
      this.handleDocumentActivated
    );
  }
  /** Unsubscribes from sysvar and document events. */
  stop() {
    O.instance().events.sysVarChanged.removeEventListener(
      this.handleSysVarChanged
    ), p.instance.events.documentActivated.removeEventListener(
      this.handleDocumentActivated
    );
  }
  /**
   * Returns the theme currently applied on the host.
   *
   * Defaults to `'dark'` when the attribute is missing.
   */
  getTheme() {
    return G(this.host) ?? "dark";
  }
  /**
   * Sets the UI theme via `COLORTHEME` when a document is open, otherwise on the host.
   *
   * @param theme - Target light or dark theme.
   */
  setTheme(e) {
    var o;
    const t = (o = p.instance.curDocument) == null ? void 0 : o.database;
    if (t) {
      O.instance().setVar(
        S.COLORTHEME,
        e === "light" ? 1 : 0,
        t
      );
      return;
    }
    this.applyTheme(e);
  }
  /**
   * Applies theme from the active document or existing host attribute on startup.
   */
  syncFromCurrentSource() {
    var o;
    const e = (o = p.instance.curDocument) == null ? void 0 : o.database;
    if (e) {
      this.applyTheme(j(e));
      return;
    }
    G(this.host);
  }
  /**
   * Calls {@link applyUiTheme} and notifies {@link onThemeChanged}.
   *
   * @param theme - Theme to apply.
   */
  applyTheme(e) {
    var t;
    ae(e, this.host), (t = this.onThemeChanged) == null || t.call(this);
  }
}
const N = "ml-ex-ui-styles";
function I() {
  if (document.getElementById(N)) return;
  const r = document.createElement("style");
  r.id = N, r.textContent = `
    .ml-ex-ui-toolbar {
      position: absolute;
      z-index: 30;
      display: flex;
      gap: 4px;
      padding: 6px;
      background: var(--ml-ui-bg, #ffffff);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      box-shadow: var(--ml-ui-shadow, 0 2px 6px rgba(0, 0, 0, 0.12));
      border-radius: 6px;
      box-sizing: border-box;
      --ml-ex-ui-toolbar-btn-size: 32px;
    }

    .ml-ex-ui-toolbar-host {
      position: relative;
    }

    .ml-ex-ui-toolbar.is-horizontal {
      flex-direction: row;
      align-items: center;
    }

    .ml-ex-ui-toolbar.is-vertical {
      flex-direction: column;
      align-items: stretch;
    }

    .ml-ex-ui-toolbar.is-disabled {
      opacity: 0.55;
      pointer-events: none;
    }

    .ml-ex-ui-toolbar[hidden] {
      display: none !important;
    }

    .ml-ex-ui-toolbar.is-collapsed .ml-ex-ui-toolbar-btn:not(.ml-ex-ui-toolbar-collapse-btn),
    .ml-ex-ui-toolbar.is-collapsed .ml-ex-ui-toolbar-separator {
      display: none;
    }

    .ml-ex-ui-toolbar-collapse-btn {
      box-sizing: border-box;
      padding: 0;
      flex-shrink: 0;
    }

    .ml-ex-ui-toolbar.is-vertical .ml-ex-ui-toolbar-collapse-btn {
      min-width: var(--ml-ex-ui-toolbar-btn-size);
      width: auto;
      min-height: calc(var(--ml-ex-ui-toolbar-btn-size) / 2);
      height: calc(var(--ml-ex-ui-toolbar-btn-size) / 2);
      margin-top: -4px;
      margin-bottom: -4px;
    }

    .ml-ex-ui-toolbar.is-horizontal .ml-ex-ui-toolbar-collapse-btn {
      min-height: var(--ml-ex-ui-toolbar-btn-size);
      height: auto;
      min-width: calc(var(--ml-ex-ui-toolbar-btn-size) / 2);
      width: calc(var(--ml-ex-ui-toolbar-btn-size) / 2);
      margin-left: -4px;
      margin-right: -4px;
    }

    .ml-ex-ui-toolbar-collapse-btn .ml-ex-ui-icon svg {
      width: calc(var(--ml-ex-ui-toolbar-btn-size) / 2);
      height: calc(var(--ml-ex-ui-toolbar-btn-size) / 2);
    }

    .ml-ex-ui-toolbar-separator {
      flex: 0 0 auto;
      background: var(--ml-ui-border, #dcdfe6);
    }

    .ml-ex-ui-toolbar.is-horizontal .ml-ex-ui-toolbar-separator {
      width: 1px;
      align-self: stretch;
      margin: 2px 4px;
      min-height: 24px;
    }

    .ml-ex-ui-toolbar.is-vertical .ml-ex-ui-toolbar-separator {
      height: 1px;
      width: auto;
      margin: 4px 2px;
      min-width: 24px;
    }

    .ml-ex-ui-toolbar-btn {
      position: relative;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      box-sizing: border-box;
      min-width: var(--ml-ex-ui-toolbar-btn-size);
      min-height: var(--ml-ex-ui-toolbar-btn-size);
      padding: 4px;
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      border-radius: 4px;
      background: var(--ml-ui-bg, #ffffff);
      color: var(--ml-ui-text, #303133);
      cursor: pointer;
      font-size: 12px;
    }

    .ml-ex-ui-toolbar-btn:hover:not(:disabled) {
      border-color: var(--ml-ui-accent, #409eff);
      color: var(--ml-ui-accent, #409eff);
    }

    .ml-ex-ui-toolbar-btn:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }

    .ml-ex-ui-toolbar-btn.has-children::after {
      content: '';
      position: absolute;
      width: 0;
      height: 0;
      border-style: solid;
    }

    .ml-ex-ui-toolbar.is-right .ml-ex-ui-toolbar-btn.has-children::after {
      left: 2px;
      top: 50%;
      margin-top: -4px;
      border-width: 4px 5px 4px 0;
      border-color: transparent var(--ml-ui-text-muted, #606266) transparent transparent;
    }

    .ml-ex-ui-toolbar.is-left .ml-ex-ui-toolbar-btn.has-children::after {
      right: 2px;
      top: 50%;
      margin-top: -4px;
      border-width: 4px 0 4px 5px;
      border-color: transparent transparent transparent var(--ml-ui-text-muted, #606266);
    }

    .ml-ex-ui-toolbar.is-top .ml-ex-ui-toolbar-btn.has-children::after {
      bottom: 2px;
      left: 50%;
      margin-left: -4px;
      border-width: 5px 4px 0 4px;
      border-color: var(--ml-ui-text-muted, #606266) transparent transparent transparent;
    }

    .ml-ex-ui-toolbar.is-bottom .ml-ex-ui-toolbar-btn.has-children::after {
      top: 2px;
      left: 50%;
      margin-left: -4px;
      border-width: 0 4px 5px 4px;
      border-color: transparent transparent var(--ml-ui-text-muted, #606266) transparent;
    }

    .ml-ex-ui-icon {
      display: inline-flex;
      width: 18px;
      height: 18px;
      align-items: center;
      justify-content: center;
    }

    .ml-ex-ui-icon svg {
      width: 18px;
      height: 18px;
    }

    .ml-ex-ui-dropdown {
      position: fixed;
      z-index: 100;
      min-width: 160px;
      padding: 4px;
      background: var(--ml-ui-bg, #ffffff);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      box-shadow: var(--ml-ui-shadow, 0 6px 18px rgba(0, 0, 0, 0.35));
      border-radius: 6px;
    }

    .ml-ex-ui-dropdown-item {
      display: flex;
      align-items: center;
      gap: 8px;
      width: 100%;
      padding: 6px 8px;
      border: none;
      border-radius: 4px;
      background: transparent;
      color: var(--ml-ui-text, #303133);
      cursor: pointer;
      font-size: 12px;
      text-align: left;
    }

    .ml-ex-ui-dropdown-item:hover {
      background: var(--ml-ui-border, rgba(0, 0, 0, 0.06));
    }

    .ml-ex-ui-layer-manager {
      position: absolute;
      z-index: 100;
      width: min(280px, calc(100% - 16px));
      max-width: calc(100% - 16px);
      min-height: 120px;
      box-sizing: border-box;
      display: flex;
      flex-direction: column;
      background: var(--ml-ui-bg, #ffffff);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      box-shadow: var(--ml-ui-shadow, 0 6px 18px rgba(0, 0, 0, 0.35));
      border-radius: 8px;
      overflow: hidden;
      color: var(--ml-ui-text, #303133);
      font-size: 12px;
    }

    .ml-ex-ui-layer-manager.is-compact {
      width: calc(100% - 16px);
      max-width: none;
      border-radius: 12px 12px 8px 8px;
    }

    .ml-ex-ui-layer-manager.is-compact .ml-ex-ui-layer-table th:first-child,
    .ml-ex-ui-layer-manager.is-compact .ml-ex-ui-layer-table td:first-child {
      width: 100%;
      max-width: 0;
    }

    .ml-ex-ui-layer-manager.is-compact .ml-ex-ui-layer-name {
      display: block;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .ml-ex-ui-layer-manager.is-hidden {
      display: none;
    }

    .ml-ex-ui-layer-manager .ml-ex-ui-layer-list {
      flex: 1;
      min-height: 0;
    }

    .ml-ex-ui-layer-manager-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 10px;
      border-bottom: 1px solid var(--ml-ui-border, #dcdfe6);
      user-select: none;
      font-weight: 600;
      flex: 0 0 auto;
    }

    .ml-ex-ui-layer-table-wrap {
      overflow: auto;
      flex: 1;
    }

    .ml-ex-ui-layer-table {
      width: 100%;
      border-collapse: collapse;
    }

    .ml-ex-ui-layer-table th,
    .ml-ex-ui-layer-table td {
      padding: 4px 8px;
      border-bottom: 1px solid var(--ml-ui-border, #dcdfe6);
      text-align: left;
    }

    .ml-ex-ui-layer-table th {
      position: sticky;
      top: 0;
      background: var(--ml-ui-bg, #ffffff);
      z-index: 1;
    }

    .ml-ex-ui-layer-table td.center,
    .ml-ex-ui-layer-table th.center {
      text-align: center;
      vertical-align: middle;
    }

    .ml-ex-ui-layer-name-header.is-sortable {
      padding: 0;
    }

    .ml-ex-ui-layer-name-sort {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      width: 100%;
      margin: 0;
      padding: 4px 8px;
      border: 0;
      background: transparent;
      color: inherit;
      font: inherit;
      text-align: left;
      cursor: pointer;
    }

    .ml-ex-ui-layer-name-sort:hover {
      color: var(--ml-ui-accent, #409eff);
    }

    .ml-ex-ui-layer-name-header.is-sorted-asc .ml-ex-ui-layer-name-sort,
    .ml-ex-ui-layer-name-header.is-sorted-desc .ml-ex-ui-layer-name-sort {
      color: var(--ml-ui-accent, #409eff);
    }

    .ml-ex-ui-layer-sort-indicator {
      display: inline-block;
      min-width: 0.75em;
      font-size: 10px;
      line-height: 1;
      opacity: 0.85;
    }

    .ml-ex-ui-layer-header-on {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
    }

    .ml-ex-ui-layer-header-on span {
      line-height: 1;
    }

    .ml-ex-ui-layer-header-on input[type='checkbox'] {
      margin: 0;
    }

    .ml-ex-ui-layer-name {
      display: inline-flex;
      align-items: center;
      gap: 2px;
    }

    .ml-ex-ui-layer-current-marker {
      color: var(--ml-ui-accent, #409eff);
      font-weight: 600;
    }

    .ml-ex-ui-layer-color {
      display: inline-block;
      width: 20px;
      height: 20px;
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      border-radius: 3px;
      cursor: pointer;
    }

    .ml-ex-ui-color-dialog-backdrop {
      position: fixed;
      inset: 0;
      z-index: 120;
      background: var(--ml-ui-overlay, rgba(0, 0, 0, 0.18));
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .ml-ex-ui-color-dialog {
      width: fit-content;
      max-width: calc(100vw - 24px);
      background: var(--ml-ui-bg, #ffffff);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      border-radius: 8px;
      box-shadow: var(--ml-ui-shadow, 0 6px 18px rgba(0, 0, 0, 0.35));
      padding: 12px;
      color: var(--ml-ui-text, #303133);
      font-family: Arial, sans-serif;
      font-size: 12px;
    }

    .ml-ex-ui-color-dialog-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 8px;
    }

    .ml-ex-ui-color-dialog-title {
      font-weight: 600;
    }

    .ml-ex-ui-color-dialog-close {
      border: none;
      background: transparent;
      color: var(--ml-ui-text-muted, #606266);
      cursor: pointer;
      font-size: 16px;
      line-height: 1;
      padding: 2px 6px;
    }

    .ml-ex-ui-aci-picker {
      --ml-ex-ui-aci-cell-size: 12px;
      font-size: 12px;
      font-family: Arial, sans-serif;
    }

    .ml-ex-ui-aci-palette-large {
      display: grid;
      grid-template-columns: repeat(24, var(--ml-ex-ui-aci-cell-size));
      gap: 1px;
      margin-bottom: 6px;
    }

    .ml-ex-ui-aci-palette-small {
      display: grid;
      grid-template-columns: repeat(9, var(--ml-ex-ui-aci-cell-size));
      gap: 1px;
    }

    .ml-ex-ui-aci-palette-gray {
      display: flex;
      align-items: center;
      justify-content: flex-start;
      gap: 4px;
      margin-bottom: 6px;
    }

    .ml-ex-ui-aci-small-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 6px;
    }

    .ml-ex-ui-aci-small-actions {
      display: flex;
      flex-direction: row;
      gap: 4px;
      margin-left: auto;
    }

    .ml-ex-ui-aci-small-actions button {
      font-size: 11px;
      padding: 2px 6px;
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      border-radius: 4px;
      background: var(--ml-ui-bg, #ffffff);
      color: var(--ml-ui-text, #303133);
      cursor: pointer;
    }

    .ml-ex-ui-aci-cell {
      width: var(--ml-ex-ui-aci-cell-size);
      height: var(--ml-ex-ui-aci-cell-size);
      padding: 0;
      border: 1px solid #999;
      cursor: pointer;
      box-sizing: border-box;
    }

    .ml-ex-ui-aci-cell:hover {
      outline: 1px solid #00a8ff;
    }

    .ml-ex-ui-aci-cell.selected {
      outline: 2px solid var(--ml-ui-accent, #409eff);
      outline-offset: -1px;
    }

    .ml-ex-ui-aci-info-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin: 4px 0;
      color: var(--ml-ui-text-muted, #606266);
    }

    .ml-ex-ui-aci-info-left {
      text-align: left;
    }

    .ml-ex-ui-aci-info-right {
      text-align: right;
    }

    .ml-ex-ui-aci-bottom-row {
      display: flex;
      align-items: stretch;
      justify-content: flex-start;
      gap: 8px;
      margin-top: 4px;
    }

    .ml-ex-ui-aci-bottom-left {
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }

    .ml-ex-ui-aci-input-row {
      display: flex;
      align-items: center;
      gap: 6px;
      margin-top: 4px;
    }

    .ml-ex-ui-aci-input-row input {
      flex: 1;
      padding: 2px 6px;
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      border-radius: 4px;
      background: var(--ml-ui-bg, #ffffff);
      color: var(--ml-ui-text, #303133);
      font-size: 12px;
      font-family: Arial, sans-serif;
    }

    .ml-ex-ui-aci-preview-box {
      width: 32px;
      min-width: 32px;
      margin-left: auto;
      align-self: stretch;
      border: 1px solid #666;
    }

    .ml-ex-ui-dialog-actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 8px;
    }

    .ml-ex-ui-btn {
      padding: 4px 12px;
      border-radius: 4px;
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      background: var(--ml-ui-bg, #ffffff);
      color: var(--ml-ui-text, #303133);
      cursor: pointer;
      font-size: 12px;
    }

    .ml-ex-ui-btn-primary {
      border-color: var(--ml-ui-accent, #409eff);
      background: var(--ml-ui-accent, #409eff);
      color: #fff;
    }

    .ml-ex-ui-toast {
      position: fixed;
      top: 16px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 200;
      padding: 8px 14px;
      border-radius: 6px;
      background: var(--ml-ui-bg, #ffffff);
      color: var(--ml-ui-text, #303133);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      box-shadow: var(--ml-ui-shadow, 0 2px 6px rgba(0, 0, 0, 0.12));
    }

    .ml-ex-ui-layer-list {
      display: flex;
      flex-direction: column;
      height: 100%;
      min-height: 0;
      overflow: hidden;
    }

    .ml-ex-ui-layer-list .ml-ex-ui-layer-table-wrap {
      flex: 1;
      min-height: 0;
    }

    .ml-ex-ui-host-dock {
      min-height: 0;
      min-width: 0;
    }

    .ml-ex-ui-host-dock:not([class*='ml-ex-ui-host-dock-']) {
      display: flex;
      flex-direction: column;
    }

    .ml-ex-ui-host-dock-top,
    .ml-ex-ui-host-dock-bottom {
      display: flex;
      flex-direction: column;
      min-height: 0;
    }

    .ml-ex-ui-host-dock-left,
    .ml-ex-ui-host-dock-right {
      display: flex;
      flex-direction: row;
      min-width: 0;
      min-height: 0;
    }

    .ml-ex-ui-dock-main {
      flex: 1 1 auto;
      min-height: 0;
      min-width: 0;
      position: relative;
      overflow: hidden;
    }

    .ml-ex-ui-dock-panel {
      --ml-ex-ui-dock-size: 240px;
      display: flex;
      flex-direction: column;
      flex: 0 0 auto;
      background: var(--ml-ui-bg, #ffffff);
      color: var(--ml-ui-text, #303133);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      font-size: 12px;
      z-index: 25;
      min-height: 0;
      min-width: 0;
      overflow: hidden;
    }

    .ml-ex-ui-dock-panel[data-open='false'] {
      display: none;
    }

    .ml-ex-ui-dock-panel[data-side='bottom'],
    .ml-ex-ui-dock-panel[data-side='top'] {
      width: 100%;
      height: var(--ml-ex-ui-dock-size);
      border-left: none;
      border-right: none;
    }

    .ml-ex-ui-dock-panel[data-side='bottom'] {
      border-bottom: none;
      border-top: none;
    }

    .ml-ex-ui-dock-panel[data-side='top'] {
      border-top: none;
      border-bottom: none;
    }

    .ml-ex-ui-dock-panel[data-side='left'],
    .ml-ex-ui-dock-panel[data-side='right'] {
      flex-direction: row;
      height: 100%;
      width: var(--ml-ex-ui-dock-size);
      border-top: none;
      border-bottom: none;
    }

    .ml-ex-ui-dock-content {
      display: flex;
      flex-direction: column;
      flex: 1 1 auto;
      min-height: 0;
      min-width: 0;
      overflow: hidden;
    }

    .ml-ex-ui-dock-panel[data-side='left'] {
      border-left: none;
      border-right: none;
    }

    .ml-ex-ui-dock-panel[data-side='right'] {
      border-right: none;
      border-left: none;
    }

    .ml-ex-ui-dock-resize-handle {
      flex: 0 0 auto;
      background: transparent;
      touch-action: none;
      z-index: 1;
    }

    .ml-ex-ui-dock-resize-handle:hover,
    .ml-ex-ui-dock-resize-handle:active {
      background: var(--ml-ui-border, rgba(0, 0, 0, 0.08));
    }

    .ml-ex-ui-dock-panel[data-side='bottom'] .ml-ex-ui-dock-resize-handle {
      order: -1;
      width: 100%;
      height: 6px;
      cursor: ns-resize;
      border-top: 1px solid var(--ml-ui-border, #dcdfe6);
    }

    .ml-ex-ui-dock-panel[data-side='top'] .ml-ex-ui-dock-resize-handle {
      order: 2;
      width: 100%;
      height: 6px;
      cursor: ns-resize;
      border-bottom: 1px solid var(--ml-ui-border, #dcdfe6);
    }

    .ml-ex-ui-dock-panel[data-side='left'] .ml-ex-ui-dock-resize-handle {
      order: 2;
      align-self: stretch;
      width: 6px;
      cursor: ew-resize;
      border-right: 1px solid var(--ml-ui-border, #dcdfe6);
    }

    .ml-ex-ui-dock-panel[data-side='right'] .ml-ex-ui-dock-resize-handle {
      order: -1;
      align-self: stretch;
      width: 6px;
      cursor: ew-resize;
      border-left: 1px solid var(--ml-ui-border, #dcdfe6);
    }

    .ml-ex-ui-dock-header {
      display: flex;
      align-items: stretch;
      flex: 0 0 auto;
      border-bottom: 1px solid var(--ml-ui-border, #dcdfe6);
      background: var(--ml-ui-bg, #ffffff);
      min-height: 28px;
    }

    .ml-ex-ui-dock-tabs-wrap {
      display: flex;
      align-items: stretch;
      flex: 1 1 auto;
      min-width: 0;
    }

    .ml-ex-ui-dock-tabs {
      display: flex;
      align-items: stretch;
      flex: 1 1 auto;
      min-width: 0;
      overflow: hidden;
    }

    .ml-ex-ui-dock-tab-overflow-btn {
      flex: 0 0 auto;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 28px;
      border: none;
      border-bottom: 2px solid transparent;
      background: transparent;
      color: var(--ml-ui-text-muted, #606266);
      font-size: 14px;
      line-height: 1;
      cursor: pointer;
    }

    .ml-ex-ui-dock-tab-overflow-btn[hidden] {
      display: none !important;
    }

    .ml-ex-ui-dock-tab-overflow-btn:hover,
    .ml-ex-ui-dock-tab-overflow-btn.is-active {
      color: var(--ml-ui-text, #303133);
      background: var(--ml-ui-border, rgba(0, 0, 0, 0.04));
    }

    .ml-ex-ui-dock-tab-overflow-btn.is-active {
      border-bottom-color: var(--ml-ui-accent, #409eff);
    }

    .ml-ex-ui-dock-tab[hidden] {
      display: none;
    }

    .ml-ex-ui-dock-tab {
      flex: 0 0 auto;
      border: none;
      border-bottom: 2px solid transparent;
      background: transparent;
      color: var(--ml-ui-text-muted, #606266);
      padding: 6px 12px;
      font-size: 12px;
      cursor: pointer;
      white-space: nowrap;
    }

    .ml-ex-ui-dock-tab:hover {
      color: var(--ml-ui-text, #303133);
      background: var(--ml-ui-border, rgba(0, 0, 0, 0.04));
    }

    .ml-ex-ui-dock-tab.is-active {
      color: var(--ml-ui-text, #303133);
      border-bottom-color: var(--ml-ui-accent, #409eff);
    }

    .ml-ex-ui-dock-actions {
      display: flex;
      align-items: center;
      flex: 0 0 auto;
      gap: 2px;
      padding: 0 4px;
    }

    .ml-ex-ui-dock-action-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 28px;
      height: 28px;
      border: none;
      border-radius: 4px;
      background: transparent;
      color: var(--ml-ui-text-muted, #606266);
      cursor: pointer;
    }

    .ml-ex-ui-dock-action-btn:hover {
      background: var(--ml-ui-border, rgba(0, 0, 0, 0.06));
      color: var(--ml-ui-text, #303133);
    }

    .ml-ex-ui-dock-body {
      flex: 1 1 auto;
      min-height: 0;
      min-width: 0;
      overflow: hidden;
      position: relative;
    }

    .ml-ex-ui-dock-tab-panel {
      position: absolute;
      inset: 0;
      overflow: auto;
    }

    .ml-ex-ui-dock-tab-panel[hidden] {
      display: none;
    }

    .ml-ex-ui-dock-side-menu {
      position: fixed;
      z-index: 110;
      min-width: 160px;
      padding: 4px 0;
      background: var(--ml-ui-bg, #ffffff);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      border-radius: 6px;
      box-shadow: var(--ml-ui-shadow, 0 6px 18px rgba(0, 0, 0, 0.35));
    }

    .ml-ex-ui-dock-side-menu-item {
      display: flex;
      align-items: center;
      gap: 8px;
      width: 100%;
      border: none;
      background: transparent;
      color: var(--ml-ui-text, #303133);
      padding: 6px 12px;
      font-size: 12px;
      cursor: pointer;
      text-align: left;
    }

    .ml-ex-ui-dock-side-menu-item:hover {
      background: var(--ml-ui-border, rgba(0, 0, 0, 0.06));
    }

    .ml-ex-ui-dock-side-menu-item.is-selected {
      color: var(--ml-ui-accent, #409eff);
    }

    .ml-ex-ui-dock-tab-overflow-menu {
      position: fixed;
      z-index: 110;
      min-width: 160px;
      padding: 4px 0;
      background: var(--ml-ui-bg, #ffffff);
      border: 1px solid var(--ml-ui-border, #dcdfe6);
      border-radius: 6px;
      box-shadow: var(--ml-ui-shadow, 0 6px 18px rgba(0, 0, 0, 0.35));
    }

    .ml-ex-ui-dock-tab-overflow-menu-item {
      display: block;
      width: 100%;
      border: none;
      background: transparent;
      color: var(--ml-ui-text, #303133);
      padding: 6px 12px;
      font-size: 12px;
      cursor: pointer;
      text-align: left;
      white-space: nowrap;
    }

    .ml-ex-ui-dock-tab-overflow-menu-item:hover {
      background: var(--ml-ui-border, rgba(0, 0, 0, 0.06));
    }

    .ml-ex-ui-dock-tab-overflow-menu-item.is-selected {
      color: var(--ml-ui-accent, #409eff);
    }

    @media (max-width: ${le}px) {
      .ml-ex-ui-host-dock-left .ml-ex-ui-dock-panel[data-open='true'][data-side='left'],
      .ml-ex-ui-host-dock-right .ml-ex-ui-dock-panel[data-open='true'][data-side='right'] {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        z-index: 40;
      }

      .ml-ex-ui-host-dock-left .ml-ex-ui-dock-panel[data-side='left'] .ml-ex-ui-dock-resize-handle,
      .ml-ex-ui-host-dock-right .ml-ex-ui-dock-panel[data-side='right'] .ml-ex-ui-dock-resize-handle {
        display: none;
      }
    }
  `, document.head.appendChild(r);
}
function ft() {
  var r;
  document.querySelector(
    ".ml-ex-ui-toolbar, .ml-ex-ui-layer-manager, .ml-ex-ui-dock-panel"
  ) || (r = document.getElementById(N)) == null || r.remove();
}
const T = 120, q = 0.75, gt = 28;
class xt {
  /**
   * @param options - Host, i18n, and initial layout options.
   */
  constructor(e) {
    this.tabs = /* @__PURE__ */ new Map(), this.overflowTabIds = [], this.resizeStartPos = 0, this.resizeStartSize = 0, this.handleResizePointerDown = (i) => {
      i.button !== 0 || !this.isPanelOpen || this.isMobileHorizontalDock() || (i.preventDefault(), this.resizePointerId = i.pointerId, this.resizeStartPos = this.side === "bottom" || this.side === "top" ? i.clientY : i.clientX, this.resizeStartSize = this.size, this.resizeHandle.setPointerCapture(i.pointerId), document.addEventListener("pointermove", this.handleResizePointerMove), document.addEventListener("pointerup", this.handleResizePointerUp), document.addEventListener("pointercancel", this.handleResizePointerUp));
    }, this.handleResizePointerMove = (i) => {
      if (this.resizePointerId !== i.pointerId) return;
      i.preventDefault();
      const n = this.side === "bottom" ? this.resizeStartPos - i.clientY : this.side === "top" ? i.clientY - this.resizeStartPos : this.side === "right" ? this.resizeStartPos - i.clientX : i.clientX - this.resizeStartPos;
      this.setSize(this.resizeStartSize + n);
    }, this.handleResizePointerUp = (i) => {
      this.resizePointerId === i.pointerId && (this.resizePointerId = void 0, this.resizeHandle.hasPointerCapture(i.pointerId) && this.resizeHandle.releasePointerCapture(i.pointerId), document.removeEventListener("pointermove", this.handleResizePointerMove), document.removeEventListener("pointerup", this.handleResizePointerUp), document.removeEventListener("pointercancel", this.handleResizePointerUp));
    }, this.handleDocumentPointerDown = (i) => {
      i.target instanceof Node && (this.sideMenuRoot && !this.sideMenuRoot.contains(i.target) && !this.sideMenuButton.contains(i.target) && this.closeSideMenu(), this.overflowMenuRoot && !this.overflowMenuRoot.contains(i.target) && !this.overflowButton.contains(i.target) && this.closeOverflowMenu());
    }, this.host = e.host, this.i18n = e.i18n, this.side = e.defaultSide ?? "left", this.isPanelOpen = e.defaultOpen ?? !1, this.defaultHeight = e.defaultHeight ?? 240, this.defaultWidth = e.defaultWidth ?? 280, this.size = this.side === "bottom" || this.side === "top" ? this.defaultHeight : this.defaultWidth, I(), this.ensureHostLayout(), this.root = document.createElement("div"), this.root.className = "ml-ex-ui-dock-panel", this.root.dataset.side = this.side, this.root.dataset.open = String(this.isPanelOpen), this.resizeHandle = document.createElement("div"), this.resizeHandle.className = "ml-ex-ui-dock-resize-handle", this.resizeHandle.addEventListener(
      "pointerdown",
      this.handleResizePointerDown
    ), this.contentEl = document.createElement("div"), this.contentEl.className = "ml-ex-ui-dock-content";
    const t = document.createElement("div");
    t.className = "ml-ex-ui-dock-header", this.tabsWrap = document.createElement("div"), this.tabsWrap.className = "ml-ex-ui-dock-tabs-wrap", this.tabsEl = document.createElement("div"), this.tabsEl.className = "ml-ex-ui-dock-tabs", this.tabsEl.setAttribute("role", "tablist"), this.overflowButton = document.createElement("button"), this.overflowButton.type = "button", this.overflowButton.className = "ml-ex-ui-dock-tab-overflow-btn", this.overflowButton.hidden = !0, this.overflowButton.textContent = "»", this.overflowButton.title = this.i18n.t("dockPanel.moreTabs"), this.overflowButton.setAttribute(
      "aria-label",
      this.i18n.t("dockPanel.moreTabs")
    ), this.overflowButton.addEventListener("click", (i) => {
      i.stopPropagation(), this.toggleOverflowMenu();
    }), this.tabsWrap.appendChild(this.tabsEl), this.tabsWrap.appendChild(this.overflowButton), this.tabOverflowObserver = new ResizeObserver(() => {
      this.scheduleUpdateTabOverflow();
    }), this.tabOverflowObserver.observe(this.tabsWrap);
    const o = document.createElement("div");
    o.className = "ml-ex-ui-dock-actions", this.sideMenuButton = document.createElement("button"), this.sideMenuButton.type = "button", this.sideMenuButton.className = "ml-ex-ui-dock-action-btn", this.sideMenuButton.title = this.i18n.t("dockPanel.dockSide"), this.sideMenuButton.setAttribute(
      "aria-label",
      this.i18n.t("dockPanel.dockSide")
    ), this.sideMenuButton.appendChild(C(Ve)), this.sideMenuButton.addEventListener("click", (i) => {
      i.stopPropagation(), this.toggleSideMenu();
    }), this.closeButton = document.createElement("button"), this.closeButton.type = "button", this.closeButton.className = "ml-ex-ui-dock-action-btn", this.closeButton.title = this.i18n.t("dockPanel.close"), this.closeButton.setAttribute("aria-label", this.i18n.t("dockPanel.close")), this.closeButton.appendChild(C(Ue)), this.closeButton.addEventListener("click", () => this.close()), o.appendChild(this.sideMenuButton), o.appendChild(this.closeButton), t.appendChild(this.tabsWrap), t.appendChild(o), this.bodyEl = document.createElement("div"), this.bodyEl.className = "ml-ex-ui-dock-body", this.contentEl.appendChild(t), this.contentEl.appendChild(this.bodyEl), this.root.appendChild(this.contentEl), this.root.appendChild(this.resizeHandle), this.ensureDockMainWrapper(), this.mountToHost(), this.applyLayoutState();
  }
  /** Whether a tab with the given id is registered. */
  hasTab(e) {
    return this.tabs.has(e);
  }
  /**
   * Registers a tab with the dock panel.
   *
   * @param tab - Tab definition.
   * @returns `true` when the tab was added; `false` if it already exists or is invalid.
   */
  addTab(e) {
    if (this.tabs.has(e.id) || !e.labelKey && !e.label) return !1;
    const t = `ml-ex-ui-dock-tab-${e.id}`, o = `ml-ex-ui-dock-tabpanel-${e.id}`, i = document.createElement("button");
    i.type = "button", i.className = "ml-ex-ui-dock-tab", i.id = t, i.setAttribute("role", "tab"), i.setAttribute("aria-controls", o), i.dataset.tabId = e.id, i.textContent = this.getTabLabel(e), i.addEventListener("click", () => {
      this.openPanel(e.id);
    });
    const n = document.createElement("div");
    return n.className = "ml-ex-ui-dock-tab-panel", n.id = o, n.setAttribute("role", "tabpanel"), n.setAttribute("aria-labelledby", t), n.dataset.tabId = e.id, n.hidden = !0, n.tabIndex = -1, n.appendChild(e.content), this.tabs.set(e.id, {
      id: e.id,
      labelKey: e.labelKey,
      label: e.label,
      tabButton: i,
      panel: n
    }), this.tabsEl.appendChild(i), this.bodyEl.appendChild(n), this.activeTabId || this.setActiveTab(e.id), this.scheduleUpdateTabOverflow(), !0;
  }
  /**
   * Moves the dock panel to a new mount element (for example when the canvas parent
   * becomes available after plugin load).
   *
   * @param newHost - New mount target.
   */
  reparentTo(e) {
    if (this.host === e) {
      this.ensureMounted(), this.applyLayoutState();
      return;
    }
    const t = this.isPanelOpen, o = this.activeTabId;
    this.closeSideMenu(), this.closeOverflowMenu(), this.releaseDockMainWrapper(), this.root.remove(), this.clearHostLayoutClasses(), this.host = e, this.ensureHostLayout(), this.ensureDockMainWrapper(), this.mountToHost(), this.isPanelOpen = t, o && this.tabs.has(o) && this.setActiveTab(o), this.ensureMounted(), this.applyLayoutState();
  }
  /** Ensures the panel root is attached to the current mount host. */
  ensureMounted() {
    this.root.isConnected || this.mountToHost();
  }
  /**
   * Removes a tab and its content panel from the dock.
   *
   * @param tabId - Tab identifier to remove.
   */
  removeTab(e) {
    const t = this.tabs.get(e);
    if (t) {
      if (t.tabButton.remove(), t.panel.remove(), this.tabs.delete(e), this.activeTabId === e) {
        const o = this.tabs.keys().next().value;
        this.activeTabId = void 0, o && this.setActiveTab(o);
      }
      this.scheduleUpdateTabOverflow();
    }
  }
  /** Whether the dock panel has any registered tabs. */
  get hasTabs() {
    return this.tabs.size > 0;
  }
  /**
   * Opens the panel and optionally activates a tab.
   *
   * @param tabId - Tab to activate.
   */
  open(e) {
    e ? this.setActiveTab(e) : this.activeTabId ? this.setActiveTab(this.activeTabId) : this.tabs.size > 0 && this.setActiveTab(this.tabs.keys().next().value), this.isPanelOpen = !0, this.ensureMounted(), this.applyLayoutState();
  }
  /** Closes the panel without destroying it. */
  close() {
    this.isPanelOpen = !1, this.closeSideMenu(), this.closeOverflowMenu(), this.applyLayoutState();
  }
  /**
   * Toggles panel visibility; when opening, activates the given tab.
   *
   * @param tabId - Tab to activate when opening.
   */
  toggle(e) {
    if (this.isPanelOpen && (!e || this.activeTabId === e)) {
      this.close();
      return;
    }
    this.open(e);
  }
  /**
   * Switches dock side and re-mounts within the host.
   *
   * @param side - New dock side.
   */
  setSide(e) {
    if (this.side === e) return;
    const t = this.side;
    this.side = e, (t === "left" || t === "right") && (e === "left" || e === "right") || (t === "top" || t === "bottom") && (e === "top" || e === "bottom") || (this.size = e === "bottom" || e === "top" ? this.defaultHeight : this.defaultWidth), this.closeSideMenu(), this.closeOverflowMenu(), this.mountToHost(), this.applyLayoutState(), this.scheduleUpdateTabOverflow();
  }
  /** Current mount host element for the dock panel root. */
  getMountHost() {
    return this.host;
  }
  /** Whether the panel is currently open. */
  get isOpen() {
    return this.isPanelOpen;
  }
  /** Current dock side. */
  getSide() {
    return this.side;
  }
  /** Current panel size in px (width for left/right, height for top/bottom). */
  getSize() {
    return this.size;
  }
  /**
   * Sets panel size in px, clamped to the dock host bounds.
   *
   * @param size - Target size in px.
   */
  setPanelSize(e) {
    this.setSize(e);
  }
  /** Current active tab id, if any. */
  get activeTab() {
    return this.activeTabId;
  }
  /** Updates tab labels and action button titles after locale change. */
  refreshLocale() {
    for (const e of this.tabs.values())
      e.tabButton.textContent = this.getTabLabel(e);
    this.sideMenuButton.title = this.i18n.t("dockPanel.dockSide"), this.sideMenuButton.setAttribute(
      "aria-label",
      this.i18n.t("dockPanel.dockSide")
    ), this.closeButton.title = this.i18n.t("dockPanel.close"), this.closeButton.setAttribute("aria-label", this.i18n.t("dockPanel.close")), this.overflowButton.title = this.i18n.t("dockPanel.moreTabs"), this.overflowButton.setAttribute(
      "aria-label",
      this.i18n.t("dockPanel.moreTabs")
    ), this.sideMenuRoot && this.renderSideMenuItems(), this.overflowMenuRoot && this.renderOverflowMenuItems(), this.scheduleUpdateTabOverflow();
  }
  /** Removes the panel from the DOM and cleans up listeners. */
  destroy() {
    var e;
    document.removeEventListener(
      "pointerdown",
      this.handleDocumentPointerDown,
      !0
    ), document.removeEventListener("pointermove", this.handleResizePointerMove), document.removeEventListener("pointerup", this.handleResizePointerUp), document.removeEventListener("pointercancel", this.handleResizePointerUp), this.tabOverflowFrame !== void 0 && (cancelAnimationFrame(this.tabOverflowFrame), this.tabOverflowFrame = void 0), (e = this.tabOverflowObserver) == null || e.disconnect(), this.tabOverflowObserver = void 0, this.closeSideMenu(), this.closeOverflowMenu(), this.releaseDockMainWrapper(), this.clearHostLayoutClasses(), this.root.remove();
  }
  openPanel(e) {
    this.setActiveTab(e), this.isPanelOpen = !0, this.applyLayoutState();
  }
  setActiveTab(e) {
    if (this.tabs.has(e)) {
      this.activeTabId = e;
      for (const t of this.tabs.values()) {
        const o = t.id === e;
        t.tabButton.classList.toggle("is-active", o), t.tabButton.setAttribute("aria-selected", String(o)), t.tabButton.tabIndex = o ? 0 : -1, t.panel.hidden = !o, o ? t.panel.removeAttribute("aria-hidden") : t.panel.setAttribute("aria-hidden", "true");
      }
      this.scheduleUpdateTabOverflow();
    }
  }
  ensureHostLayout() {
    getComputedStyle(this.host).position === "static" && (this.host.style.position = "relative"), this.host.classList.contains("ml-ex-ui-host-dock") || this.host.classList.add("ml-ex-ui-host-dock");
  }
  /**
   * Groups existing mount-target children so flex shrink applies to the canvas slot only.
   */
  ensureDockMainWrapper() {
    var o;
    if ((o = this.dockMainWrapper) != null && o.isConnected) return;
    const e = [];
    if (Array.from(this.host.childNodes).forEach((i) => {
      i instanceof HTMLElement && i.classList.contains("ml-ex-ui-dock-panel") || e.push(i);
    }), e.length === 0) return;
    const t = document.createElement("div");
    t.className = "ml-ex-ui-dock-main", e.forEach((i) => t.appendChild(i)), this.host.appendChild(t), this.dockMainWrapper = t;
  }
  /** Moves canvas content out of the dock wrapper and restores the original host tree. */
  releaseDockMainWrapper() {
    var e;
    if (!((e = this.dockMainWrapper) != null && e.isConnected)) {
      this.dockMainWrapper = void 0;
      return;
    }
    for (; this.dockMainWrapper.firstChild; )
      this.host.insertBefore(
        this.dockMainWrapper.firstChild,
        this.dockMainWrapper
      );
    this.dockMainWrapper.remove(), this.dockMainWrapper = void 0;
  }
  clearHostLayoutClasses() {
    this.host.classList.remove(
      "ml-ex-ui-host-dock",
      "ml-ex-ui-host-dock-top",
      "ml-ex-ui-host-dock-bottom",
      "ml-ex-ui-host-dock-left",
      "ml-ex-ui-host-dock-right"
    );
  }
  mountToHost() {
    if (this.ensureDockMainWrapper(), this.root.isConnected && this.root.remove(), this.side === "left" || this.side === "top") {
      this.host.insertBefore(this.root, this.host.firstChild);
      return;
    }
    this.host.appendChild(this.root);
  }
  applyLayoutState() {
    this.root.dataset.side = this.side, this.root.dataset.open = String(this.isPanelOpen), this.host.classList.remove(
      "ml-ex-ui-host-dock-top",
      "ml-ex-ui-host-dock-bottom",
      "ml-ex-ui-host-dock-left",
      "ml-ex-ui-host-dock-right"
    ), this.isPanelOpen && this.host.classList.add(`ml-ex-ui-host-dock-${this.side}`), this.root.style.setProperty("--ml-ex-ui-dock-size", `${this.size}px`), this.scheduleUpdateTabOverflow();
  }
  setSize(e) {
    const t = this.getMaxSize();
    this.size = Math.max(T, Math.min(t, e)), this.root.style.setProperty("--ml-ex-ui-dock-size", `${this.size}px`), this.scheduleUpdateTabOverflow();
  }
  getMaxSize() {
    return this.side === "bottom" || this.side === "top" ? Math.max(
      T,
      this.host.clientHeight * q
    ) : this.isMobileHorizontalDock() ? Math.max(T, this.host.clientWidth) : Math.max(T, this.host.clientWidth * q);
  }
  /** Whether the dock uses full-width overlay layout on narrow viewports. */
  isMobileHorizontalDock() {
    return this.side !== "left" && this.side !== "right" ? !1 : de();
  }
  toggleSideMenu() {
    if (this.sideMenuRoot) {
      this.closeSideMenu();
      return;
    }
    this.closeOverflowMenu(), this.openSideMenu();
  }
  openSideMenu() {
    this.sideMenuRoot = document.createElement("div"), this.sideMenuRoot.className = "ml-ex-ui-dock-side-menu", this.sideMenuRoot.setAttribute("role", "menu"), this.renderSideMenuItems();
    const e = this.sideMenuButton.getBoundingClientRect();
    this.host.appendChild(this.sideMenuRoot), this.sideMenuRoot.style.top = `${e.bottom + 4}px`, this.sideMenuRoot.style.left = `${Math.max(8, e.right - 160)}px`, this.syncOutsidePointerListener();
  }
  renderSideMenuItems() {
    if (!this.sideMenuRoot) return;
    this.sideMenuRoot.replaceChildren(), [
      { side: "top", labelKey: "dockPanel.dockTop", icon: J },
      {
        side: "bottom",
        labelKey: "dockPanel.dockBottom",
        icon: Q
      },
      {
        side: "left",
        labelKey: "dockPanel.dockLeft",
        icon: ee
      },
      {
        side: "right",
        labelKey: "dockPanel.dockRight",
        icon: te
      }
    ].forEach((t) => {
      const o = document.createElement("button");
      o.type = "button", o.className = "ml-ex-ui-dock-side-menu-item", o.setAttribute("role", "menuitem"), t.side === this.side && o.classList.add("is-selected"), o.appendChild(C(t.icon));
      const i = document.createElement("span");
      i.textContent = this.i18n.t(t.labelKey), o.appendChild(i), o.addEventListener("click", (n) => {
        n.stopPropagation(), this.setSide(t.side), this.closeSideMenu();
      }), this.sideMenuRoot.appendChild(o);
    });
  }
  closeSideMenu() {
    var e;
    (e = this.sideMenuRoot) == null || e.remove(), this.sideMenuRoot = void 0, this.syncOutsidePointerListener();
  }
  syncOutsidePointerListener() {
    document.removeEventListener(
      "pointerdown",
      this.handleDocumentPointerDown,
      !0
    ), (this.sideMenuRoot || this.overflowMenuRoot) && document.addEventListener(
      "pointerdown",
      this.handleDocumentPointerDown,
      !0
    );
  }
  scheduleUpdateTabOverflow() {
    this.tabOverflowFrame === void 0 && (this.tabOverflowFrame = requestAnimationFrame(() => {
      this.tabOverflowFrame = void 0, this.updateTabOverflow();
    }));
  }
  updateTabOverflow() {
    const e = Array.from(this.tabs.values());
    if (e.length === 0) {
      this.overflowButton.hidden = !0, this.overflowTabIds = [];
      return;
    }
    this.overflowButton.hidden = !0, e.forEach((a) => {
      a.tabButton.hidden = !1;
    });
    const t = this.tabsWrap.clientWidth;
    if (t <= 0) return;
    if (e.reduce(
      (a, l) => a + l.tabButton.offsetWidth,
      0
    ) <= t) {
      this.overflowTabIds = [], this.overflowButton.hidden = !0, this.overflowButton.classList.remove("is-active"), this.overflowMenuRoot && this.closeOverflowMenu();
      return;
    }
    const i = this.activeTabId ?? e[0].id, n = t - gt, s = new Set(e.map((a) => a.id)), d = /* @__PURE__ */ new Set(), c = () => e.filter((a) => s.has(a.id)).reduce((a, l) => a + l.tabButton.offsetWidth, 0);
    for (; s.size > 1 && c() > n; ) {
      let a;
      for (let l = e.length - 1; l >= 0; l -= 1) {
        const h = e[l].id;
        if (!(h === i || !s.has(h))) {
          a = h;
          break;
        }
      }
      if (!a) break;
      s.delete(a), d.add(a);
    }
    if (!s.has(i))
      for (d.delete(i), s.add(i); s.size > 1 && c() > n; ) {
        let a;
        for (let l = e.length - 1; l >= 0; l -= 1) {
          const h = e[l].id;
          if (!(h === i || !s.has(h))) {
            a = h;
            break;
          }
        }
        if (!a) break;
        s.delete(a), d.add(a);
      }
    e.forEach((a) => {
      a.tabButton.hidden = d.has(a.id);
    }), this.overflowTabIds = e.filter((a) => d.has(a.id)).map((a) => a.id), this.overflowButton.hidden = this.overflowTabIds.length === 0, this.overflowButton.classList.toggle(
      "is-active",
      this.overflowTabIds.includes(i)
    ), this.overflowMenuRoot && this.overflowTabIds.length === 0 ? this.closeOverflowMenu() : this.overflowMenuRoot && this.renderOverflowMenuItems();
  }
  getTabLabel(e) {
    return e.label ? e.label : e.labelKey ? this.i18n.t(e.labelKey) : "";
  }
  toggleOverflowMenu() {
    if (this.overflowMenuRoot) {
      this.closeOverflowMenu();
      return;
    }
    this.closeSideMenu(), this.openOverflowMenu();
  }
  openOverflowMenu() {
    if (this.overflowTabIds.length === 0) return;
    this.overflowMenuRoot = document.createElement("div"), this.overflowMenuRoot.className = "ml-ex-ui-dock-tab-overflow-menu", this.overflowMenuRoot.setAttribute("role", "menu"), this.renderOverflowMenuItems();
    const e = this.overflowButton.getBoundingClientRect();
    this.host.appendChild(this.overflowMenuRoot), this.overflowMenuRoot.style.top = `${e.bottom + 4}px`, this.overflowMenuRoot.style.left = `${Math.max(8, e.right - 180)}px`, this.syncOutsidePointerListener();
  }
  renderOverflowMenuItems() {
    this.overflowMenuRoot && (this.overflowMenuRoot.replaceChildren(), this.overflowTabIds.forEach((e) => {
      const t = this.tabs.get(e);
      if (!t) return;
      const o = document.createElement("button");
      o.type = "button", o.className = "ml-ex-ui-dock-tab-overflow-menu-item", o.setAttribute("role", "menuitem"), e === this.activeTabId && o.classList.add("is-selected"), o.textContent = this.getTabLabel(t), o.addEventListener("click", (i) => {
        i.stopPropagation(), this.openPanel(e), this.closeOverflowMenu();
      }), this.overflowMenuRoot.appendChild(o);
    }));
  }
  closeOverflowMenu() {
    var e;
    (e = this.overflowMenuRoot) == null || e.remove(), this.overflowMenuRoot = void 0, this.syncOutsidePointerListener();
  }
}
const vt = Array.from({ length: 9 }, (r, e) => e + 1), wt = Array.from({ length: 240 }, (r, e) => e + 10), yt = Array.from({ length: 6 }, (r, e) => e + 250);
class kt {
  /**
   * Builds the dialog DOM and appends it to the theme host.
   *
   * @param i18n - i18n helper for dialog labels.
   * @param themeHost - Viewer host so `--ml-ui-*` CSS variables are inherited.
   * @param initialColor - Optional initial selection.
   */
  constructor(e, t, o) {
    this.i18n = e, this.selectedIndex = null, I(), this.selectedIndex = this.toColorIndex(o), this.backdrop = document.createElement("div"), this.backdrop.className = "ml-ex-ui-color-dialog-backdrop", this.backdrop.addEventListener("mousedown", (x) => {
      x.target === this.backdrop && this.finish(null);
    });
    const i = document.createElement("div");
    i.className = "ml-ex-ui-color-dialog", i.addEventListener("mousedown", (x) => x.stopPropagation());
    const n = document.createElement("div");
    n.className = "ml-ex-ui-color-dialog-header";
    const s = document.createElement("div");
    s.className = "ml-ex-ui-color-dialog-title", s.textContent = this.i18n.t("colorPicker.title");
    const d = document.createElement("button");
    d.type = "button", d.className = "ml-ex-ui-color-dialog-close", d.setAttribute("aria-label", "Close"), d.textContent = "×", d.addEventListener("click", () => this.finish(null)), n.appendChild(s), n.appendChild(d), i.appendChild(n);
    const c = document.createElement("div");
    c.className = "ml-ex-ui-aci-picker", c.appendChild(
      this.createPalette(wt, "ml-ex-ui-aci-palette-large")
    );
    const a = document.createElement("div");
    a.className = "ml-ex-ui-aci-small-row", a.appendChild(
      this.createPalette(vt, "ml-ex-ui-aci-palette-small")
    );
    const l = document.createElement("div");
    l.className = "ml-ex-ui-aci-small-actions";
    const h = document.createElement("button");
    h.type = "button", h.textContent = "ByLayer", h.addEventListener("click", () => this.selectIndex(256));
    const u = document.createElement("button");
    u.type = "button", u.textContent = "ByBlock", u.addEventListener("click", () => this.selectIndex(0)), l.appendChild(h), l.appendChild(u), a.appendChild(l), c.appendChild(a), c.appendChild(
      this.createPalette(yt, "ml-ex-ui-aci-palette-gray")
    );
    const m = document.createElement("div");
    m.className = "ml-ex-ui-aci-bottom-row";
    const b = document.createElement("div");
    b.className = "ml-ex-ui-aci-bottom-left";
    const f = document.createElement("div");
    f.className = "ml-ex-ui-aci-info-row", this.indexLabel = document.createElement("span"), this.indexLabel.className = "ml-ex-ui-aci-info-left", this.rgbLabel = document.createElement("span"), this.rgbLabel.className = "ml-ex-ui-aci-info-right", f.appendChild(this.indexLabel), f.appendChild(this.rgbLabel), b.appendChild(f);
    const L = document.createElement("div");
    L.className = "ml-ex-ui-aci-input-row";
    const R = document.createElement("span");
    R.textContent = this.i18n.t("colorPicker.input"), this.input = document.createElement("input"), this.input.placeholder = this.i18n.t("colorPicker.inputPlaceholder"), this.selectedIndex != null && (this.input.value = String(this.selectedIndex)), this.input.addEventListener("blur", () => this.applyInput()), this.input.addEventListener("keydown", (x) => {
      x.key === "Enter" && this.applyInput();
    }), L.appendChild(R), L.appendChild(this.input), b.appendChild(L), this.previewBox = document.createElement("div"), this.previewBox.className = "ml-ex-ui-aci-preview-box", m.appendChild(b), m.appendChild(this.previewBox), c.appendChild(m), i.appendChild(c);
    const P = document.createElement("div");
    P.className = "ml-ex-ui-dialog-actions";
    const E = document.createElement("button");
    E.type = "button", E.className = "ml-ex-ui-btn", E.textContent = this.i18n.t("colorPicker.cancel"), E.addEventListener("click", () => this.finish(null));
    const M = document.createElement("button");
    M.type = "button", M.className = "ml-ex-ui-btn ml-ex-ui-btn-primary", M.textContent = this.i18n.t("colorPicker.ok"), M.addEventListener("click", () => this.finish(this.toSelectedColor())), P.appendChild(E), P.appendChild(M), i.appendChild(P), i.querySelectorAll(".ml-ex-ui-aci-cell").forEach((x) => {
      x.addEventListener("click", () => {
        this.selectIndex(Number(x.dataset.index));
      });
    }), this.updateInfo(), this.backdrop.appendChild(i), t.appendChild(this.backdrop);
  }
  /**
   * Returns a promise resolved when the user confirms or cancels the dialog.
   *
   * @returns Selected color, or `null` on cancel or backdrop click.
   */
  open() {
    return new Promise((e) => {
      this.resolve = e;
    });
  }
  /**
   * Removes the dialog and resolves the {@link open} promise.
   *
   * @param color - Selected color, or `null` when dismissed.
   */
  finish(e) {
    var t;
    this.backdrop.remove(), (t = this.resolve) == null || t.call(this, e), this.resolve = void 0;
  }
  /**
   * Selects an ACI index and refreshes the UI.
   *
   * @param index - ACI color index (0, 1–255, or 256).
   */
  selectIndex(e) {
    this.selectedIndex = e, this.input.value = String(e), this.backdrop.querySelectorAll(".ml-ex-ui-aci-cell").forEach((t) => {
      t.classList.toggle(
        "selected",
        Number(t.dataset.index) === e
      );
    }), this.updateInfo();
  }
  /**
   * Applies manual color input from the text field.
   */
  applyInput() {
    const e = this.parseInput(this.input.value);
    if (e == null) {
      this.input.value = this.selectedIndex != null ? String(this.selectedIndex) : "";
      return;
    }
    this.selectIndex(e);
  }
  /**
   * Updates index, RGB, and preview display for the current selection.
   */
  updateInfo() {
    if (this.selectedIndex == null) {
      this.indexLabel.textContent = this.i18n.t("colorPicker.index"), this.rgbLabel.textContent = this.i18n.t("colorPicker.rgb"), this.previewBox.style.background = "#000";
      return;
    }
    if (this.indexLabel.textContent = `${this.i18n.t("colorPicker.index")}${this.selectedIndex}`, this.selectedIndex === 0 || this.selectedIndex === 256) {
      this.rgbLabel.textContent = this.i18n.t("colorPicker.rgb"), this.previewBox.style.background = "#000";
      return;
    }
    const e = new y();
    e.colorIndex = this.selectedIndex, this.rgbLabel.textContent = `${this.i18n.t("colorPicker.rgb")}${e.red}, ${e.green}, ${e.blue}`, this.previewBox.style.background = this.rgb(this.selectedIndex);
  }
  /**
   * Builds a grid of clickable ACI swatches.
   *
   * @param indices - ACI color indices to include.
   * @param className - CSS class for the palette container.
   */
  createPalette(e, t) {
    const o = document.createElement("div");
    return o.className = t, e.forEach((i) => {
      const n = document.createElement("button");
      n.type = "button", n.className = "ml-ex-ui-aci-cell", n.dataset.index = String(i), n.style.background = this.rgb(i), this.selectedIndex === i && n.classList.add("selected"), o.appendChild(n);
    }), o;
  }
  /**
   * Returns the CSS color for an ACI index.
   *
   * @param index - ACI color index (1–255).
   */
  rgb(e) {
    const t = new y();
    return t.colorIndex = e, t.cssColor || "#FFFFFF";
  }
  /**
   * Extracts an ACI index from an initial color, when applicable.
   *
   * @param color - Optional initial color.
   */
  toColorIndex(e) {
    return e ? e.isByLayer ? 256 : e.isByBlock ? 0 : e.isByACI && e.colorIndex != null ? e.colorIndex : null : null;
  }
  /**
   * Parses manual color input as an ACI index or convertible color string.
   *
   * @param value - User input (0–256, BYLAYER, BYBLOCK, or a color string).
   */
  parseInput(e) {
    const t = e.trim().toUpperCase();
    if (t === "BYLAYER") return 256;
    if (t === "BYBLOCK") return 0;
    if (/^\d+$/.test(t)) {
      const i = Number(t);
      return i >= 0 && i <= 256 ? i : null;
    }
    const o = y.fromString(t);
    return !o || o.isByLayer ? 256 : o.isByBlock ? 0 : o.isByACI && o.colorIndex != null ? o.colorIndex : null;
  }
  /**
   * Builds the confirmed {@link AcCmColor} from the current selection.
   */
  toSelectedColor() {
    if (this.selectedIndex == null) return null;
    if (this.selectedIndex === 256) {
      const e = new y();
      return e.setByLayer(), e;
    }
    if (this.selectedIndex === 0) {
      const e = new y();
      return e.setByBlock(), e;
    }
    return new y(ce.ByACI, this.selectedIndex);
  }
}
class Ct {
  /**
   * @param options - Editor, i18n, host, and display options.
   */
  constructor(e) {
    if (this.nameSortOrder = "none", this.handleDocumentActivated = () => {
      this.bindToActiveDocument(), this.renderRows();
    }, this.handleLayersChanged = () => {
      this.renderRows();
    }, this.editor = e.editor, this.i18n = e.i18n, this.host = e.host, this.showHeader = e.showHeader ?? !1, I(), this.element = document.createElement("div"), this.element.className = "ml-ex-ui-layer-list", this.showHeader) {
      const b = document.createElement("div");
      b.className = "ml-ex-ui-layer-manager-header";
      const f = document.createElement("span");
      this.titleEl = f, f.textContent = e.i18n.t("layerManager.title"), b.appendChild(f), this.element.appendChild(b);
    }
    const t = document.createElement("div");
    t.className = "ml-ex-ui-layer-table-wrap";
    const o = document.createElement("table");
    o.className = "ml-ex-ui-layer-table";
    const i = document.createElement("thead"), n = document.createElement("tr"), s = document.createElement("th");
    this.nameHeaderEl = s, s.className = "ml-ex-ui-layer-name-header is-sortable", s.setAttribute("role", "columnheader"), s.setAttribute("aria-sort", "none");
    const d = document.createElement("button");
    d.type = "button", d.className = "ml-ex-ui-layer-name-sort";
    const c = document.createElement("span");
    this.nameHeaderLabelEl = c, c.textContent = e.i18n.t("layerManager.name");
    const a = document.createElement("span");
    this.nameSortIndicatorEl = a, a.className = "ml-ex-ui-layer-sort-indicator", a.setAttribute("aria-hidden", "true"), d.appendChild(c), d.appendChild(a), d.addEventListener("click", () => {
      this.cycleNameSortOrder();
    }), s.appendChild(d), this.updateNameSortHeader();
    const l = document.createElement("th");
    l.className = "center";
    const h = document.createElement("div");
    h.className = "ml-ex-ui-layer-header-on";
    const u = document.createElement("span");
    this.onLabelEl = u, u.textContent = e.i18n.t("layerManager.on"), this.masterCheckbox = document.createElement("input"), this.masterCheckbox.type = "checkbox", this.masterCheckbox.addEventListener("change", () => {
      const b = this.activeLayerStore;
      b && (this.masterCheckbox.checked ? b.setAllLayersOn() : b.setAllLayersOffExceptCurrent());
    }), h.appendChild(u), h.appendChild(this.masterCheckbox), l.appendChild(h);
    const m = document.createElement("th");
    m.className = "center", this.colorHeaderEl = m, m.textContent = e.i18n.t("layerManager.color"), n.appendChild(s), n.appendChild(l), n.appendChild(m), i.appendChild(n), this.tbody = document.createElement("tbody"), o.appendChild(i), o.appendChild(this.tbody), t.appendChild(o), this.element.appendChild(t), this.editor.events.documentActivated.addEventListener(
      this.handleDocumentActivated
    ), this.bindToActiveDocument(), this.renderRows();
  }
  /** Layer store for the active document, when one is open. */
  get activeLayerStore() {
    var e;
    return (e = this.editor.curDocument) == null ? void 0 : e.layerStore;
  }
  /** Subscribes to the active document's layer store after document switches. */
  bindToActiveDocument() {
    this.subscribedLayerStore && this.subscribedLayerStore.events.changed.removeEventListener(
      this.handleLayersChanged
    ), this.subscribedLayerStore = this.activeLayerStore, this.subscribedLayerStore && this.subscribedLayerStore.events.changed.addEventListener(
      this.handleLayersChanged
    );
  }
  /** Updates header labels after a locale change. */
  refreshLocale() {
    this.titleEl && (this.titleEl.textContent = this.i18n.t("layerManager.title")), this.nameHeaderLabelEl.textContent = this.i18n.t("layerManager.name"), this.onLabelEl.textContent = this.i18n.t("layerManager.on"), this.colorHeaderEl.textContent = this.i18n.t("layerManager.color"), this.updateNameSortHeader();
  }
  /** Cycles name-column sort: none → ascending → descending → none. */
  cycleNameSortOrder() {
    this.nameSortOrder === "none" ? this.nameSortOrder = "asc" : this.nameSortOrder === "asc" ? this.nameSortOrder = "desc" : this.nameSortOrder = "none", this.updateNameSortHeader(), this.renderRows();
  }
  /** Syncs name-header aria/title/indicator with {@link nameSortOrder}. */
  updateNameSortHeader() {
    var o;
    const e = this.nameSortOrder === "asc" ? "layerManager.sortByNameDesc" : this.nameSortOrder === "desc" ? "layerManager.sortByNameNone" : "layerManager.sortByNameAsc", t = this.i18n.t(e);
    this.nameHeaderEl.title = t, (o = this.nameHeaderEl.querySelector("button")) == null || o.setAttribute("aria-label", t), this.nameHeaderEl.setAttribute(
      "aria-sort",
      this.nameSortOrder === "asc" ? "ascending" : this.nameSortOrder === "desc" ? "descending" : "none"
    ), this.nameHeaderEl.classList.toggle(
      "is-sorted-asc",
      this.nameSortOrder === "asc"
    ), this.nameHeaderEl.classList.toggle(
      "is-sorted-desc",
      this.nameSortOrder === "desc"
    ), this.nameSortIndicatorEl.textContent = this.nameSortOrder === "asc" ? "▲" : this.nameSortOrder === "desc" ? "▼" : "";
  }
  /**
   * Returns layers ordered by the current name sort setting.
   *
   * @param layers - Layer snapshots from the store.
   */
  getSortedLayers(e) {
    if (this.nameSortOrder === "none")
      return e;
    const t = this.nameSortOrder === "asc" ? 1 : -1;
    return [...e].sort(
      (o, i) => t * o.name.localeCompare(i.name, void 0, {
        numeric: !0,
        sensitivity: "base"
      })
    );
  }
  /** Removes event listeners. Does not remove DOM (caller owns mount point). */
  destroy() {
    this.editor.events.documentActivated.removeEventListener(
      this.handleDocumentActivated
    ), this.subscribedLayerStore && this.subscribedLayerStore.events.changed.removeEventListener(
      this.handleLayersChanged
    );
  }
  /** Rebuilds table body rows from {@link AcApLayerStore} data. */
  renderRows() {
    const e = this.activeLayerStore;
    if (this.tbody.replaceChildren(), !e) {
      this.masterCheckbox.checked = !1, this.masterCheckbox.indeterminate = !1;
      return;
    }
    const t = this.getSortedLayers(e.getLayers()), o = e.getCurrentLayerName();
    t.forEach((s) => {
      this.tbody.appendChild(this.createRow(s, o));
    });
    const i = t.length > 0 && t.every((s) => s.isOn), n = t.some((s) => s.isOn);
    this.masterCheckbox.checked = i, this.masterCheckbox.indeterminate = n && !i;
  }
  /**
   * Creates a table row for one layer.
   *
   * @param layer - Layer snapshot to display.
   * @param currentLayer - Name of the current drawing layer (`CLAYER`).
   */
  createRow(e, t) {
    const o = document.createElement("tr");
    o.addEventListener("dblclick", () => {
      var h;
      ((h = p.instance.curView) == null ? void 0 : h.zoomToFitLayer(
        e.name
      )) && this.showToast(
        this.i18n.t("layerManager.zoomToLayer", { layer: e.name })
      );
    });
    const i = document.createElement("td"), n = document.createElement("span");
    if (n.className = "ml-ex-ui-layer-name", n.textContent = e.name, e.name === t) {
      const l = document.createElement("span");
      l.className = "ml-ex-ui-layer-current-marker", l.textContent = "*", l.title = this.i18n.t("layerManager.currentLayer"), l.setAttribute("aria-hidden", "true"), n.appendChild(l);
    }
    i.appendChild(n);
    const s = document.createElement("td");
    s.className = "center";
    const d = document.createElement("input");
    d.type = "checkbox", d.checked = e.isOn, d.addEventListener("change", () => {
      var l;
      (l = this.activeLayerStore) == null || l.setLayerOn(e.name, d.checked);
    }), s.appendChild(d);
    const c = document.createElement("td");
    c.className = "center";
    const a = document.createElement("span");
    return a.className = "ml-ex-ui-layer-color", a.style.background = e.cssColor, a.addEventListener("click", async () => {
      var m;
      const l = y.fromString(e.color), u = await new kt(
        this.i18n,
        this.host,
        l ?? void 0
      ).open();
      u && ((m = this.activeLayerStore) == null || m.setLayerColor(e.name, u));
    }), c.appendChild(a), o.appendChild(i), o.appendChild(s), o.appendChild(c), o;
  }
  /**
   * Shows a short-lived toast message at the top of the viewport.
   *
   * @param message - Text to display.
   */
  showToast(e) {
    const t = document.createElement("div");
    t.className = "ml-ex-ui-toast", t.textContent = e, document.body.appendChild(t), window.setTimeout(() => t.remove(), 1500);
  }
}
class Et {
  /**
   * @param i18n - i18n helper for item labels.
   * @param items - Submenu items to render.
   * @param anchor - Toolbar button used for positioning.
   * @param themeHost - Theme host so `--ml-ui-*` CSS variables are inherited.
   */
  constructor(e, t, o, i) {
    this.i18n = e, this.themeHost = i, this.handleDocumentClick = (n) => {
      n.target instanceof Node && (this.root.contains(n.target) || this.close());
    }, this.root = document.createElement("div"), this.root.className = "ml-ex-ui-dropdown", this.root.setAttribute("role", "menu"), t.forEach((n) => {
      const s = document.createElement("button");
      s.type = "button", s.className = "ml-ex-ui-dropdown-item", s.setAttribute("role", "menuitem"), n.icon && s.appendChild(C(n.icon));
      const d = document.createElement("span");
      d.textContent = n.label ? this.i18n.t(n.label) : n.id, s.appendChild(d), s.addEventListener("click", (c) => {
        var a;
        c.stopPropagation(), (a = this.onSelect) == null || a.call(this, n), this.close();
      }), this.root.appendChild(s);
    }), this.themeHost.appendChild(this.root), this.positionNear(o), document.addEventListener("mousedown", this.handleDocumentClick, !0);
  }
  /**
   * Sets the callback invoked when a menu item is selected.
   *
   * @param handler - Selection handler.
   */
  setOnSelect(e) {
    this.onSelect = e;
  }
  /**
   * Sets the callback invoked when the menu closes.
   *
   * @param handler - Close handler.
   */
  setOnClose(e) {
    this.onClose = e;
  }
  /** Detaches the menu and removes the document click listener. */
  close() {
    var e;
    document.removeEventListener("mousedown", this.handleDocumentClick, !0), this.root.remove(), (e = this.onClose) == null || e.call(this);
  }
  /**
   * Positions the menu below the anchor, flipping above when near the viewport edge.
   *
   * @param anchor - Reference button bounding box.
   */
  positionNear(e) {
    const t = e.getBoundingClientRect(), o = this.root.getBoundingClientRect();
    let i = t.bottom + 4, n = t.left;
    i + o.height > window.innerHeight - 8 && (i = t.top - o.height - 4), n + o.width > window.innerWidth - 8 && (n = window.innerWidth - o.width - 8), this.root.style.top = `${Math.max(8, i)}px`, this.root.style.left = `${Math.max(8, n)}px`;
  }
}
class Mt {
  /**
   * @param options - Host, placement, items, i18n, and command callback.
   */
  constructor(e) {
    this.options = e, this.isDisabled = !1, this.openMode = k.Read, this.hasDocument = !1, this.selectedChildByParent = /* @__PURE__ */ new Map(), this.visible = !0, this.handleDocumentActivated = () => {
      var t;
      this.hasDocument = !!p.instance.curDocument, this.isDisabled = !1, this.syncRootClasses(), this.openMode = ((t = p.instance.curDocument) == null ? void 0 : t.openMode) ?? k.Read, this.renderButtons();
    }, this.handleDocumentToBeOpened = () => {
      this.isDisabled = !0, this.syncRootClasses();
    }, I(), this.mountHost = e.host, this.themeHost = e.themeHost ?? e.host, this.edgeOffset = e.edgeOffset ?? 8, this.items = e.items, this.collapsed = !!e.collapsible && !!e.defaultCollapsed, this.seedSelectedChildren(e.items), this.ensureMountHostLayout(), this.root = document.createElement("div"), this.syncRootClasses(), this.root.setAttribute("role", "toolbar"), this.mountHost.appendChild(this.root), this.setupResizeObserver(), p.instance.events.documentActivated.addEventListener(
      this.handleDocumentActivated
    ), p.instance.events.documentToBeOpened.addEventListener(
      this.handleDocumentToBeOpened
    ), this.handleDocumentActivated();
  }
  /**
   * Replaces the toolbar item list and re-renders buttons.
   *
   * @param items - New toolbar items.
   */
  updateItems(e) {
    this.items = e, this.seedSelectedChildren(e), this.renderButtons();
  }
  /** Refreshes open mode and re-renders (e.g. after locale or theme change). */
  refresh() {
    var e;
    this.openMode = ((e = p.instance.curDocument) == null ? void 0 : e.openMode) ?? k.Read, this.renderButtons();
  }
  /**
   * Moves the toolbar to another host edge and updates orientation classes.
   *
   * @param placement - Target edge placement.
   */
  setPlacement(e) {
    this.options.placement !== e && (this.options.placement = e, this.selectedChildByParent.set(
      "toolbar-placement",
      `placement-${e}`
    ), this.syncRootClasses(), this.renderButtons());
  }
  /** Current inset from the canvas edge in px. */
  getEdgeOffset() {
    return this.edgeOffset;
  }
  /**
   * Sets the inset from the canvas edge and reclamps toolbar position.
   *
   * @param offset - Distance in px (clamped to >= 0).
   */
  setEdgeOffset(e) {
    this.edgeOffset = Math.max(0, e), this.scheduleSyncPosition();
  }
  /**
   * Moves the toolbar to another canvas mount element.
   *
   * @param newHost - New canvas container.
   */
  reparentTo(e) {
    var t;
    this.mountHost !== e && ((t = this.resizeObserver) == null || t.disconnect(), this.root.remove(), this.mountHost = e, this.ensureMountHostLayout(), this.mountHost.appendChild(this.root), this.setupResizeObserver(), this.scheduleSyncPosition());
  }
  /**
   * Sets the active submenu child for a parent button.
   *
   * @param parentId - Parent toolbar item id.
   * @param childId - Selected child item id.
   */
  setSelectedChild(e, t) {
    this.selectedChildByParent.set(e, t);
  }
  /** Current toolbar edge placement. */
  get placement() {
    return this.options.placement;
  }
  /** Whether the toolbar is collapsed to the toggle button only. */
  get isCollapsed() {
    return this.collapsed;
  }
  /** Whether the toolbar root is visible. */
  get isVisible() {
    return this.visible;
  }
  /**
   * Shows or hides the entire toolbar.
   *
   * @param visible - Target visibility.
   */
  setVisible(e) {
    var t, o, i;
    this.visible !== e && (this.visible = e, this.root.hidden = !e, e || ((t = this.openDropdown) == null || t.close(), this.openDropdown = void 0, (i = (o = this.options).onCollapse) == null || i.call(o)));
  }
  /**
   * Returns the layer toolbar button, expanding a collapsed toolbar first.
   */
  getLayerButtonAnchor() {
    return this.options.collapsible && this.collapsed && this.setCollapsed(!1), this.root.querySelector('[data-toolbar-item-id="layer"]') ?? void 0;
  }
  /**
   * Sets collapsed state without toggling.
   *
   * @param collapsed - Target collapsed state.
   */
  setCollapsed(e) {
    var t, o, i;
    !this.options.collapsible || this.collapsed === e || (this.collapsed = e, e && ((t = this.openDropdown) == null || t.close(), this.openDropdown = void 0, (i = (o = this.options).onCollapse) == null || i.call(o)), this.syncRootClasses(), this.syncCollapseToggleButton(), this.scheduleSyncPosition());
  }
  /** Removes listeners, closes dropdowns, and detaches the toolbar DOM. */
  destroy() {
    var e, t;
    this.layoutFrame !== void 0 && (cancelAnimationFrame(this.layoutFrame), this.layoutFrame = void 0), (e = this.resizeObserver) == null || e.disconnect(), this.resizeObserver = void 0, (t = this.openDropdown) == null || t.close(), p.instance.events.documentActivated.removeEventListener(
      this.handleDocumentActivated
    ), p.instance.events.documentToBeOpened.removeEventListener(
      this.handleDocumentToBeOpened
    ), this.root.remove();
  }
  /**
   * Returns the CSS orientation class suffix for the current placement.
   *
   * @returns `'vertical'` for left/right, `'horizontal'` for top/bottom.
   */
  getOrientationClass() {
    return this.options.placement === "left" || this.options.placement === "right" ? "vertical" : "horizontal";
  }
  /** Applies placement, collapsed, and disabled classes on the root element. */
  syncRootClasses() {
    const e = [
      "ml-ex-ui-toolbar",
      `is-${this.getOrientationClass()}`,
      `is-${this.options.placement}`
    ];
    this.collapsed && e.push("is-collapsed"), this.isDisabled && e.push("is-disabled"), this.root.className = e.join(" ");
  }
  /** Toggles collapsed state when {@link AcExToolbarOptions.collapsible} is enabled. */
  toggleCollapsed() {
    this.setCollapsed(!this.collapsed);
  }
  /**
   * Chevron for the collapse toggle: vertical placements use up/down;
   * horizontal placements (top/bottom) use left/right.
   */
  getCollapseToggleIcon() {
    return this.options.placement === "top" || this.options.placement === "bottom" ? this.collapsed ? Ze : $e : this.collapsed ? Fe : We;
  }
  /** Updates collapse toggle icon and labels after locale or state changes. */
  syncCollapseToggleButton(e) {
    const t = e ?? this.root.querySelector(
      '[data-toolbar-item-id="toolbar-collapse"]'
    );
    if (!t) return;
    const o = this.collapsed ? "toolbar.expand" : "toolbar.collapse";
    t.replaceChildren(C(this.getCollapseToggleIcon())), t.title = this.options.i18n.t(o), t.setAttribute("aria-label", t.title), t.setAttribute("aria-expanded", String(!this.collapsed));
  }
  /** Appends separator and collapse toggle when collapsible mode is enabled. */
  appendCollapseToggle() {
    if (!this.options.collapsible) return;
    const e = document.createElement("div");
    e.className = "ml-ex-ui-toolbar-separator", e.setAttribute("role", "separator"), this.root.appendChild(e);
    const t = document.createElement("button");
    t.type = "button", t.className = "ml-ex-ui-toolbar-btn ml-ex-ui-toolbar-collapse-btn", t.dataset.toolbarItemId = "toolbar-collapse", this.syncCollapseToggleButton(t), t.addEventListener("click", (o) => {
      o.stopPropagation(), this.toggleCollapsed();
    }), this.root.appendChild(t);
  }
  /** Rebuilds all toolbar buttons from {@link items}. */
  renderButtons() {
    var t;
    (t = this.openDropdown) == null || t.close(), this.openDropdown = void 0, this.root.replaceChildren(), D(this.items, this.openMode).forEach((o) => {
      var d;
      if (g(o)) {
        const c = document.createElement("div");
        c.className = "ml-ex-ui-toolbar-separator", c.setAttribute("role", "separator"), o.id && (c.dataset.toolbarItemId = o.id), this.root.appendChild(c);
        return;
      }
      const i = nt(
        o,
        this.selectedChildByParent.get(o.id)
      ), n = document.createElement("button");
      if (n.type = "button", n.className = "ml-ex-ui-toolbar-btn", n.title = i.label ? this.options.i18n.t(i.label) : i.id, n.setAttribute("aria-label", n.title), n.dataset.toolbarItemId = i.id, (d = i.children) != null && d.length && n.classList.add("has-children"), i.icon)
        n.appendChild(C(i.icon));
      else if (i.label) {
        const c = document.createElement("span");
        c.textContent = this.options.i18n.t(i.label), c.style.fontSize = "11px", c.style.padding = "0 4px", n.appendChild(c);
      }
      const s = st(i) && (this.isDisabled || !this.hasDocument) || at(i);
      n.disabled = s, n.addEventListener("click", (c) => {
        var a, l;
        if (c.stopPropagation(), !n.disabled) {
          if ((a = i.children) != null && a.length) {
            const h = D(
              i.children,
              this.openMode
            );
            if (h.length === 0) return;
            (l = this.openDropdown) == null || l.close();
            const u = new Et(
              this.options.i18n,
              h,
              n,
              this.themeHost
            );
            u.setOnSelect((m) => {
              o.childIcon === "selected" && this.selectedChildByParent.set(o.id, m.id), m.action ? m.action() : m.command && this.options.onCommand(m.command), (o.childIcon === "selected" || o.toggle) && this.renderButtons();
            }), u.setOnClose(() => {
              this.openDropdown === u && (this.openDropdown = void 0);
            }), this.openDropdown = u;
            return;
          }
          i.anchorAction ? i.anchorAction(n) : i.action ? i.action() : i.command && this.options.onCommand(i.command), o.toggle && window.setTimeout(() => this.renderButtons(), 0);
        }
      }), this.root.appendChild(n);
    }), this.appendCollapseToggle(), this.scheduleSyncPosition();
  }
  ensureMountHostLayout() {
    getComputedStyle(this.mountHost).position === "static" && (this.mountHost.style.position = "relative"), this.mountHost.classList.add("ml-ex-ui-toolbar-host");
  }
  setupResizeObserver() {
    var e;
    (e = this.resizeObserver) == null || e.disconnect(), this.resizeObserver = new ResizeObserver(() => {
      this.scheduleSyncPosition();
    }), this.resizeObserver.observe(this.mountHost);
  }
  scheduleSyncPosition() {
    this.layoutFrame === void 0 && (this.layoutFrame = requestAnimationFrame(() => {
      this.layoutFrame = void 0, this.syncPosition();
    }));
  }
  /** Positions the toolbar inside the canvas, clamped to the current host bounds. */
  syncPosition() {
    if (!this.root.isConnected || this.root.hidden) return;
    const e = this.edgeOffset, t = this.mountHost.clientWidth, o = this.mountHost.clientHeight;
    if (t <= 0 || o <= 0) return;
    this.root.style.top = "", this.root.style.bottom = "", this.root.style.left = "", this.root.style.right = "", this.root.style.transform = "", this.root.style.maxWidth = "", this.root.style.maxHeight = "";
    const i = this.root.offsetWidth, n = this.root.offsetHeight, s = this.options.placement;
    if (s === "top" || s === "bottom") {
      const l = Math.max(e, t - i - e), h = (t - i) / 2, u = Math.min(l, Math.max(e, h));
      this.root.style.left = `${u}px`, this.root.style.maxWidth = `${Math.max(0, t - e * 2)}px`, s === "top" ? this.root.style.top = `${e}px` : this.root.style.bottom = `${e}px`;
      return;
    }
    const d = Math.max(e, o - n - e), c = (o - n) / 2, a = Math.min(d, Math.max(e, c));
    this.root.style.top = `${a}px`, this.root.style.maxHeight = `${Math.max(0, o - e * 2)}px`, s === "left" ? this.root.style.left = `${e}px` : this.root.style.right = `${e}px`;
  }
  /** Seeds submenu selection from {@link AcExToolbarItem.selectedChildId}. */
  seedSelectedChildren(e) {
    for (const t of e)
      g(t) || t.childIcon === "selected" && t.selectedChildId && this.selectedChildByParent.set(t.id, t.selectedChildId);
  }
}
const w = "layers";
class Lt {
  /**
   * @param options - Toolbar, layer manager, dock panel, and host configuration.
   */
  constructor(e = {}) {
    this.options = e, this.name = lt, this.version = ue.version, this.description = "Framework-agnostic toolbar and layer manager UI", this.layerUiControllerHolder = new me(), this.baseToolbarItems = [], this.toolbarItemsInput = "default", this.hasLayerToolbarItem = !1, this.dockPanelExplicitlyEnabled = !1, this.toolbarPlacement = "right", this.toolbarCollapsible = !1, this.toolbarEdgeOffset = 8, this.registeredCommands = [], this.handleLocaleChanged = () => {
      var t, o, i;
      (t = this.layerListView) == null || t.refreshLocale(), (o = this.dockPanel) == null || o.refreshLocale(), (i = this.toolbar) == null || i.refresh();
    }, this.handleDocumentActivatedForDock = () => {
      var t;
      this.hasLayerToolbarItem && this.mountLayerDockUi(), this.tryUpgradeDockMountTarget(), (t = this.dockPanel) == null || t.ensureMounted(), this.tryUpgradeToolbarMountTarget();
    };
  }
  /**
   * Adds a tab to the dock panel and opens it.
   * Creates the dock panel container when it does not exist yet.
   *
   * @param tab - Tab definition.
   * @returns Whether the tab was added.
   */
  addDockPanelTab(e) {
    return !e.labelKey && !e.label || (this.ensureDockReady(), !this.dockPanel) || !this.dockPanel.addTab(e) ? !1 : (this.dockPanel.open(e.id), !0);
  }
  /** Whether the dock panel is open. */
  isDockPanelOpen() {
    var e;
    return ((e = this.dockPanel) == null ? void 0 : e.isOpen) ?? !1;
  }
  /** Whether a dock panel tab with the given id is registered. */
  hasDockPanelTab(e) {
    var t;
    return ((t = this.dockPanel) == null ? void 0 : t.hasTab(e)) ?? !1;
  }
  /**
   * Opens the dock panel and activates a tab, or closes the panel when that tab
   * is already active.
   *
   * @param tabId - Tab to toggle.
   * @returns `true` when applied; `false` when the tab or dock panel is unavailable.
   */
  toggleDockPanelTab(e) {
    var t;
    return !((t = this.dockPanel) != null && t.hasTab(e)) || (this.ensureDockReady(), !this.dockPanel) ? !1 : (this.dockPanel.toggle(e), !0);
  }
  /**
   * Opens or closes the dock panel.
   *
   * @param open - Target open state.
   * @returns `true` when applied; `false` when the dock panel is unavailable.
   */
  setDockPanelOpen(e) {
    return e ? (this.ensureDockReady(), this.dockPanel ? (this.dockPanel.open(), !0) : (console.warn(
      "[SimpleUiPlugin] setDockPanelOpen skipped: dock panel is unavailable."
    ), !1)) : (this.dockPanel && this.dockPanel.close(), !0);
  }
  /** Returns the dock panel side, if the dock panel exists. */
  getDockPanelSide() {
    var e;
    return (e = this.dockPanel) == null ? void 0 : e.getSide();
  }
  /** Returns the dock panel size in px, if the dock panel exists. */
  getDockPanelSize() {
    var e;
    return (e = this.dockPanel) == null ? void 0 : e.getSize();
  }
  /**
   * Sets the dock panel width or height in px.
   *
   * @param size - Target size in px.
   * @returns `true` when applied; `false` when the dock panel is unavailable.
   */
  setDockPanelSize(e) {
    return this.ensureDockReady(), this.dockPanel ? (this.dockPanel.setPanelSize(e), !0) : (console.warn(
      "[SimpleUiPlugin] setDockPanelSize skipped: dock panel is unavailable."
    ), !1);
  }
  /** Returns the toolbar item configuration last passed to {@link setToolbarItems}. */
  getToolbarItems() {
    return this.toolbarItemsInput;
  }
  /**
   * Replaces the entire toolbar item list at runtime.
   *
   * Unlike `toolbar.appendItems`, this replaces the full `items` collection.
   * Preset references and `'default'` are resolved using the same rules as
   * initial plugin load.
   *
   * @param items - Full toolbar layout definition.
   * @param layoutSwitcher - Optional layout submenu button prepended before `items`.
   */
  setToolbarItems(e, t) {
    if (!this.toolbar) return;
    this.toolbarItemsInput = e;
    const o = this.resolveBaseToolbarItems(e);
    this.baseToolbarItems = t ? Ke(o, t) : o, this.syncLayerToolbarItem(), this.renderToolbarItems();
  }
  /** Returns the viewer toolbar edge placement. */
  getToolbarPlacement() {
    return this.toolbarPlacement;
  }
  /**
   * Moves the viewer toolbar to another host edge.
   *
   * @param placement - Target edge placement.
   * @returns `true` when applied; `false` when the toolbar is unavailable.
   */
  setToolbarPlacement(e) {
    return this.toolbar ? (this.applyToolbarPlacement(e), !0) : (console.warn(
      "[SimpleUiPlugin] setToolbarPlacement skipped: toolbar is unavailable."
    ), !1);
  }
  /** Whether the viewer toolbar is visible. */
  isToolbarVisible() {
    var e;
    return ((e = this.toolbar) == null ? void 0 : e.isVisible) ?? !1;
  }
  /**
   * Shows or hides the viewer toolbar.
   *
   * @param visible - Target visibility.
   * @returns `true` when applied; `false` when the toolbar is unavailable.
   */
  setToolbarVisible(e) {
    var t;
    return this.toolbar ? (this.toolbar.setVisible(e), e || (t = this.dockPanel) == null || t.close(), !0) : (console.warn(
      "[SimpleUiPlugin] setToolbarVisible skipped: toolbar is unavailable."
    ), !1);
  }
  /** Whether the viewer toolbar is collapsed to its toggle button. */
  isToolbarCollapsed() {
    var e;
    return ((e = this.toolbar) == null ? void 0 : e.isCollapsed) ?? !1;
  }
  /**
   * Collapses or expands the viewer toolbar when {@link toolbar.collapsible} is enabled.
   *
   * @param collapsed - Target collapsed state.
   * @returns `true` when applied; `false` when the toolbar is unavailable or not collapsible.
   */
  setToolbarCollapsed(e) {
    return this.toolbar ? this.toolbarCollapsible ? (this.toolbar.setCollapsed(e), !0) : (console.warn(
      "[SimpleUiPlugin] setToolbarCollapsed skipped: toolbar is not collapsible."
    ), !1) : (console.warn(
      "[SimpleUiPlugin] setToolbarCollapsed skipped: toolbar is unavailable."
    ), !1);
  }
  /** Returns the viewer toolbar inset from the canvas edge in px. */
  getToolbarEdgeOffset() {
    var e;
    return ((e = this.toolbar) == null ? void 0 : e.getEdgeOffset()) ?? this.toolbarEdgeOffset;
  }
  /**
   * Sets the viewer toolbar inset from the canvas edge.
   *
   * @param offset - Distance in px (clamped to >= 0).
   * @returns `true` when applied; `false` when the toolbar is unavailable.
   */
  setToolbarEdgeOffset(e) {
    return this.toolbar ? (this.toolbarEdgeOffset = Math.max(0, e), this.toolbar.setEdgeOffset(this.toolbarEdgeOffset), !0) : (console.warn(
      "[SimpleUiPlugin] setToolbarEdgeOffset skipped: toolbar is unavailable."
    ), !1);
  }
  /**
   * Creates UI components, registers commands, and starts theme sync.
   *
   * @param _context - Application context (unused).
   * @param commandManager - Command stack used to register `layer`.
   */
  onLoad(e, t) {
    var s, d, c;
    mt(), this.commandManager = t;
    const o = Ge(this.options), i = o.host ?? ((s = p.instance.curView) == null ? void 0 : s.container) ?? document.body;
    this.hostEl = i, this.dockPanelMountTargetOption = (d = this.options.dockPanel) == null ? void 0 : d.mountTarget, this.toolbarMountTargetOption = (c = this.options.toolbar) == null ? void 0 : c.mountTarget, this.toolbarPlacement = o.toolbar.placement ?? "right", this.toolbarCollapsible = o.toolbar.collapsible ?? !1, this.toolbarEdgeOffset = o.toolbar.edgeOffset ?? 8, this.dockPanelExplicitlyEnabled = o.dockPanel.enabled === !0, this.dockPanelDefaults = {
      defaultOpen: o.dockPanel.defaultOpen ?? !1,
      defaultSide: o.dockPanel.defaultSide ?? "left",
      defaultHeight: o.dockPanel.defaultHeight ?? 240,
      defaultWidth: o.dockPanel.defaultWidth ?? 280
    }, this.themeSync = new bt(i, () => {
      var a;
      return (a = this.toolbar) == null ? void 0 : a.refresh();
    }), this.themeSync.start(), this.i18n = new pt(), v.events.localeChanged.addEventListener(this.handleLocaleChanged), p.instance.events.documentActivated.addEventListener(
      this.handleDocumentActivatedForDock
    );
    const n = o.toolbar.enabled;
    if (this.toolbarItemsInput = o.toolbar.items ?? "default", this.baseToolbarItems = n ? W(o.toolbar, this.getToolbarContext()) : [], this.hasLayerToolbarItem = A(
      this.baseToolbarItems,
      "layer"
    ), o.shouldCreateDockPanel && this.ensureDockPanel(), this.hasLayerToolbarItem && (this.mountLayerDockUi(), this.registerLayerCommand(t)), n) {
      const a = this.getToolbarMountEl() ?? i;
      this.toolbarMountEl = a, this.toolbar = new Mt({
        host: a,
        themeHost: i,
        placement: this.toolbarPlacement,
        edgeOffset: this.toolbarEdgeOffset,
        items: this.baseToolbarItems,
        i18n: this.i18n,
        collapsible: o.toolbar.collapsible,
        defaultCollapsed: o.toolbar.defaultCollapsed,
        onCollapse: () => {
          var l;
          (l = this.dockPanel) == null || l.close();
        },
        onCommand: (l) => {
          p.instance.sendStringToExecute(l);
        }
      });
    }
  }
  /** Resolves the canvas element that receives the floating toolbar. */
  getToolbarMountEl() {
    if (this.hostEl)
      return Z(this.hostEl, this.toolbarMountTargetOption);
  }
  /**
   * Moves the toolbar from a host fallback to the canvas container once available.
   */
  tryUpgradeToolbarMountTarget() {
    if (this.toolbarMountTargetOption || !this.hostEl || !this.toolbar)
      return;
    const e = Z(this.hostEl);
    e === this.toolbarMountEl || e === this.hostEl || this.toolbarMountEl === this.hostEl && (this.toolbar.reparentTo(e), this.toolbarMountEl = e);
  }
  /** Context passed when resolving default toolbar presets. */
  getToolbarContext() {
    return {
      getTheme: () => {
        var e;
        return ((e = this.themeSync) == null ? void 0 : e.getTheme()) ?? "dark";
      },
      setTheme: (e) => {
        var t;
        return (t = this.themeSync) == null ? void 0 : t.setTheme(e);
      },
      getLocale: () => v.currentLocale,
      toggleLocale: () => this.toggleLocale(),
      getPlacement: () => this.toolbarPlacement,
      setPlacement: (e) => {
        this.applyToolbarPlacement(e);
      }
    };
  }
  /** Resolves raw toolbar input into concrete toolbar items. */
  resolveBaseToolbarItems(e) {
    return W(
      { items: e, appendItems: void 0 },
      this.getToolbarContext()
    );
  }
  /** Applies {@link baseToolbarItems} to the toolbar. */
  renderToolbarItems() {
    var e;
    (e = this.toolbar) == null || e.updateItems(this.baseToolbarItems);
  }
  /** Mounts or tears down layer UI when the layer toolbar button is added or removed. */
  syncLayerToolbarItem() {
    const e = this.hasLayerToolbarItem, t = A(this.baseToolbarItems, "layer");
    this.hasLayerToolbarItem = t, t && !e ? (this.ensureLayerCommandRegistered(), this.mountLayerDockUi()) : !t && e && (this.teardownLayerUi(), this.unregisterLayerCommand());
  }
  /** Removes the `layer` command when the layer toolbar button is removed at runtime. */
  unregisterLayerCommand() {
    if (!this.commandManager) return;
    const e = _.SYSTEMT_COMMAND_GROUP_NAME, t = this.registeredCommands.findIndex((o) => o.name === "layer");
    t !== -1 && (this.commandManager.removeCmd(e, "layer"), this.registeredCommands.splice(t, 1));
  }
  /** Registers the `layer` command when a layer button appears at runtime. */
  ensureLayerCommandRegistered() {
    this.commandManager && (this.registeredCommands.some((e) => e.name === "layer") || this.registerLayerCommand(this.commandManager));
  }
  /** Registers the `layer` command with dock preparation wired in. */
  registerLayerCommand(e) {
    const t = _.SYSTEMT_COMMAND_GROUP_NAME;
    e.addCommand(
      t,
      "layer",
      "layer",
      this.createLayerCommand()
    ), this.registeredCommands.push({ group: t, name: "layer" });
  }
  /** Creates the `layer` command that prepares the dock panel before opening layers. */
  createLayerCommand() {
    return new pe({
      prepare: () => this.prepareLayerDockForCommand(),
      toggle: () => this.layerUiControllerHolder.toggleFromCommand()
    });
  }
  /** Ensures the dock panel and layers tab exist for the `layer` command. */
  prepareLayerDockForCommand() {
    this.mountLayerDockUi(), this.tryUpgradeDockMountTarget();
  }
  /** Ensures the dock panel exists, layers tab is mounted, and mount target is current. */
  ensureDockReady() {
    if (!this.dockPanel) {
      this.prepareDockPanel();
      return;
    }
    this.hasLayerToolbarItem && !this.dockPanel.hasTab(w) && this.mountLayerDockUi(), this.tryUpgradeDockMountTarget(), this.dockPanel.ensureMounted();
  }
  /** Ensures the dock panel exists, is mounted on the current target, and has layer tabs when applicable. */
  prepareDockPanel() {
    this.hasLayerToolbarItem ? this.mountLayerDockUi() : this.ensureDockPanel(), this.tryUpgradeDockMountTarget();
  }
  /** Ensures the dock panel container exists. */
  ensureDockPanel() {
    const e = this.getDockMountEl();
    !e || !this.i18n || !this.dockPanelDefaults || this.dockPanel || (this.dockPanel = new xt({
      host: e,
      i18n: this.i18n,
      defaultSide: this.dockPanelDefaults.defaultSide,
      defaultOpen: this.dockPanelDefaults.defaultOpen,
      defaultHeight: this.dockPanelDefaults.defaultHeight,
      defaultWidth: this.dockPanelDefaults.defaultWidth
    }));
  }
  /** Resolves the dock mount element (lazy; canvas parent may appear after load). */
  getDockMountEl() {
    if (this.hostEl)
      return V(this.hostEl, this.dockPanelMountTargetOption);
  }
  /**
   * Moves the dock panel from a host fallback to the canvas parent once available.
   */
  tryUpgradeDockMountTarget() {
    if (this.dockPanelMountTargetOption || !this.hostEl || !this.dockPanel)
      return;
    const e = V(this.hostEl), t = this.dockPanel.getMountHost();
    t !== e && (t !== this.hostEl || e === this.hostEl || (this.dockPanel.reparentTo(e), this.refreshLayerDockController()));
  }
  /** Rebinds the layer dock controller after the dock panel moves. */
  refreshLayerDockController() {
    var e, t;
    (e = this.dockPanel) != null && e.hasTab(w) && ((t = this.layerDockController) == null || t.destroy(), this.layerDockController = new U(
      this.dockPanel,
      w
    ), this.layerUiControllerHolder.current = this.layerDockController);
  }
  /** Mounts the layer list in the dock panel layers tab. */
  mountLayerDockUi() {
    if (!this.hostEl || !this.i18n || (this.ensureDockPanel(), !this.dockPanel)) return;
    if (this.dockPanel.hasTab(w)) {
      this.refreshLayerDockController();
      return;
    }
    if (this.layerListView = new Ct({
      editor: p.instance,
      i18n: this.i18n,
      host: this.hostEl,
      showHeader: !1
    }), !this.dockPanel.addTab({
      id: w,
      labelKey: "dockPanel.tab.layers",
      content: this.layerListView.element
    })) {
      this.layerListView.destroy(), this.layerListView = void 0;
      return;
    }
    this.layerDockController = new U(
      this.dockPanel,
      w
    ), this.layerUiControllerHolder.current = this.layerDockController;
  }
  /** Tears down active layer UI without removing the dock shell. */
  teardownLayerUi() {
    var e, t, o, i;
    (e = this.dockPanel) == null || e.close(), (t = this.dockPanel) == null || t.removeTab(w), (o = this.layerListView) == null || o.destroy(), this.layerListView = void 0, (i = this.layerDockController) == null || i.destroy(), this.layerDockController = void 0, this.layerUiControllerHolder.current = void 0, this.dockPanel && !this.dockPanelExplicitlyEnabled && !this.dockPanel.hasTabs && (this.dockPanel.destroy(), this.dockPanel = void 0);
  }
  /** Updates toolbar placement. */
  applyToolbarPlacement(e) {
    var t;
    this.toolbarPlacement = e, (t = this.toolbar) == null || t.setPlacement(e);
  }
  /**
   * Tears down UI, unregisters commands, and removes injected styles if unused.
   *
   * @param _context - Application context (unused).
   * @param commandManager - Command stack used to remove registered commands.
   */
  onUnload(e, t) {
    var o, i, n;
    v.events.localeChanged.removeEventListener(this.handleLocaleChanged), p.instance.events.documentActivated.removeEventListener(
      this.handleDocumentActivatedForDock
    );
    for (const s of this.registeredCommands)
      t.removeCmd(s.group, s.name);
    this.registeredCommands = [], this.teardownLayerUi(), (o = this.toolbar) == null || o.destroy(), (i = this.dockPanel) == null || i.destroy(), this.toolbar = void 0, this.toolbarMountEl = void 0, this.toolbarMountTargetOption = void 0, this.dockPanel = void 0, this.hostEl = void 0, this.dockPanelMountTargetOption = void 0, this.baseToolbarItems = [], this.toolbarItemsInput = "default", this.hasLayerToolbarItem = !1, this.commandManager = void 0, this.i18n = void 0, (n = this.themeSync) == null || n.stop(), this.themeSync = void 0, ft();
  }
  /** Toggles {@link AcApI18n.currentLocale} between English and Chinese. */
  toggleLocale() {
    const e = v.currentLocale === "en" ? "zh" : "en";
    v.setCurrentLocale(e);
  }
}
function At(r = {}) {
  return new Lt(r);
}
export {
  zt as AcApLayerStore,
  Lt as AcApSimpleUiPlugin,
  pt as AcExI18n,
  lt as SIMPLE_UI_PLUGIN_NAME,
  tt as createDefaultToolbarPresetMap,
  At as createSimpleUiPlugin,
  Ot as createToolbarLayoutSwitcher,
  It as createToolbarSeparator,
  Ke as prependToolbarLayoutSwitcher,
  mt as registerSimpleUiI18n,
  Rt as registerSimpleUiPlugin,
  St as toolbarPreset
};
