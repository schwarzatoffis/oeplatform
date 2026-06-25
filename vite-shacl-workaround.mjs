// Workaround to load shacl-form without HTMLElement being available
export const loadShaclForm = async () => {
  try {
    await import("@ulb-darmstadt/shacl-form");
    console.log("shacl-form plugin loaded");
  } catch (error) {
    console.warn("Failed to load shacl-form plugin:", error.message);
  }
};