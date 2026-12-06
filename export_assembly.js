const pcbs = await eda.dmt_Pcb.getAllPcbsInfo() ?? [];
const board = __CLI__.args.board;
const matches = board ? pcbs.filter(pcb => pcb.name === board || pcb.uuid === board) : pcbs;
if (matches.length !== 1) {
    const names = pcbs.map(pcb => `${pcb.name} (${pcb.uuid})`).join(", ");
    throw new Error(`Select exactly one PCB. Available PCBs: ${names || "(none)"}`);
}
const editor = eda.dmt_EditorControl;
const tab = await editor.openDocument(matches[0].uuid);
if (!tab || !await editor.waitForDocumentReady(tab, 20000)) {
    throw new Error("PCB document did not become ready");
}
const manufacture = eda.pcb_ManufactureData;
const bom = await manufacture.getBomFile("bom", "csv");
const pnp = await manufacture.getPickAndPlaceFile("pnp", "csv", "mm");
if (!bom?.size || !pnp?.size) {
    throw new Error("EDA did not export both BOM and pick-and-place data");
}
const decoder = new TextDecoder("utf-16le", { fatal: true });
return {
    bom: decoder.decode(await bom.arrayBuffer()),
    pnp: decoder.decode(await pnp.arrayBuffer()),
};
