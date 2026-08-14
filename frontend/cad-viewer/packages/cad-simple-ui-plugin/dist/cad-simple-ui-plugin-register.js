async function e(i, t = {}) {
  const { createSimpleUiPlugin: a } = await import("@mlightcad/cad-simple-ui-plugin");
  await i.loadPlugin(a(t));
}
export {
  e as registerSimpleUiPlugin
};
