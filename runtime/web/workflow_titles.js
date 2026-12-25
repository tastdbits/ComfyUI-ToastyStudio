import { app } from "../../scripts/app.js";

const installed = new Set();
app.registerExtension({
    name: "ToastyStudio.WorkflowTitles",
    beforeRegisterNodeDef(_class, data) {
        if (data.name?.startsWith("XStudio")) installed.add(data.name);
    },
    beforeConfigureGraph(graph) {
        for (const node of graph?.nodes ?? []) {
            if (installed.has(node.type)) {
                if (typeof node.title === "string") {
                    node.title = node.title.replace(/^\d+\s*\/\s*/, "");
                    if (node.type === "XStudioKreaLibrary" && node.title === "Krea 2 Style Library") {
                        node.title = "Krea 2 Style Library (ToastyStudio)";
                    }
                }
            }
        }
    }
});
