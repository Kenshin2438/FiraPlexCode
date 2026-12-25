(function () {
  const root = document.documentElement;
  const family = document.getElementById("family");
  const weight = document.getElementById("weight");
  const size = document.getElementById("size");
  const liga = document.getElementById("liga");
  const status = document.getElementById("font-status");
  const styles = Array.from(weight.options).flatMap(({ text, value }) => [
    [text, "normal", value], [`${text} italic`, "italic", value]
  ]);
  const weightAliases = { normal: "400", bold: "700" };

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
    const results = await Promise.all(styles.map(async ([label, style, value]) => {
      const face = faces.find(f => f.style === style && (weightAliases[f.weight] || f.weight) === value);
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
      : `${name}: all ${styles.length} styles loaded.`;
  }
  function setWeight() {
    root.style.setProperty("--fw", weight.value);
  }
  function setSize() {
    root.style.setProperty("--fs", `${size.value}px`);
  }
  function setLiga() {
    const enabled = liga.checked ? 1 : 0;
    root.style.setProperty("--ff-feat", `"calt" ${enabled}, "liga" ${enabled}`);
  }

  family.addEventListener("change", setFamily);
  weight.addEventListener("change", setWeight);
  size.addEventListener("change", setSize);
  liga.addEventListener("change", setLiga);

  setFamily();
  setWeight();
  setSize();
  setLiga();
})();
