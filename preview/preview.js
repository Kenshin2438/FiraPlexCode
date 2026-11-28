(function () {
  const root = document.documentElement;
  const family = document.getElementById("family");
  const size = document.getElementById("size");
  const liga = document.getElementById("liga");
  const status = document.getElementById("font-status");

  async function setFamily() {
    const name = family.value;
    root.style.setProperty("--ff", `"${name}"`);
    if (!document.fonts) {
      status.textContent = "This browser cannot report whether the web fonts loaded.";
      return;
    }

    status.textContent = `Loading ${name}…`;
    // Inspect the declared faces: shorthand matching can silently return the
    // nearest weight/style or an empty match when the stylesheet is missing.
    const faces = Array.from(document.fonts).filter(face =>
      face.family.replace(/^["']|["']$/g, "") === name
    );
    const results = await Promise.all([
      ["Regular", "normal", "400"], ["Bold", "normal", "700"],
      ["Italic", "italic", "400"], ["Bold italic", "italic", "700"]
    ].map(async ([label, style, weight]) => {
      const keyword = weight === "400" ? "normal" : "bold";
      const face = faces.find(f => f.style === style && (f.weight === weight || f.weight === keyword));
      try {
        if (face) { await face.load(); return null; }
      } catch {
        // The stylesheet exists, but the font file could not be loaded.
      }
      return label;
    }));
    if (family.value !== name) return;
    const missing = results.filter(Boolean);
    status.textContent = missing.length
      ? `${name}: could not load ${missing.join(", ")}. Check that dist/web was built and is being served.`
      : `${name}: all four styles loaded.`;
  }
  function setSize() {
    root.style.setProperty("--fs", `${size.value}px`);
  }
  function setLiga() {
    const enabled = liga.checked ? 1 : 0;
    root.style.setProperty("--ff-feat", `"calt" ${enabled}, "liga" ${enabled}`);
  }

  family.addEventListener("change", setFamily);
  size.addEventListener("change", setSize);
  liga.addEventListener("change", setLiga);

  setFamily();
  setSize();
  setLiga();
})();
