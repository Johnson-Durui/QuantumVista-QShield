import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  simulateCircuitTimeline,
  exportOpenQasm2,
  parseOpenQasm2,
  transpileCircuitToTopology,
  stateFidelity,
} from "../web/js/core/simulator.mjs";
import { simulateMicrowavePulse } from "../web/js/core/pulse.mjs";
import {
  runGroverTimeline,
  simulateBB84Protocol,
  otpEncryptDecrypt,
  runThreeQubitQEC,
  runZneExtrapolation,
  solveVqeH2,
  solveQaoaMaxCut,
  BrowserVQC,
} from "../web/js/core/algorithms.mjs";
import {
  BrowserStabilizerTableau,
  localEvaluateSteaneOrShor,
  localPortfolioSolve,
} from "../web/js/core/enterprise_sim.mjs";

test("JS Simulator: Bell entanglement, Bloch partial trace & OpenQASM roundtrip", () => {
  const ops = [
    { name: "h", targets: [0] },
    { name: "cx", controls: [0], targets: [1] },
  ];
  const snaps = simulateCircuitTimeline(2, ops);
  const last = snaps[snaps.length - 1];
  assert.ok(Math.abs(last.basis[0].prob - 0.5) < 1e-9);
  assert.ok(Math.abs(last.basis[3].prob - 0.5) < 1e-9);
  assert.ok(Math.abs(last.bloch[0].purity - 0.5) < 1e-9);

  const qasm = exportOpenQasm2(2, ops);
  const parsed = parseOpenQasm2(qasm);
  const snaps2 = simulateCircuitTimeline(parsed.numQubits, parsed.ops);
  assert.ok(Math.abs(stateFidelity(last.rawState, snaps2[snaps2.length - 1].rawState) - 1.0) < 1e-9);
});

test("JS Topology Router: Non-adjacent 5Q circuit preserves fidelity on LINEAR_5Q", () => {
  const ops = [
    { name: "h", targets: [0] },
    { name: "cx", controls: [0], targets: [4] },
    { name: "ccx", controls: [0, 2], targets: [4] },
  ];
  const ideal = simulateCircuitTimeline(5, ops).at(-1).rawState;
  const rep = transpileCircuitToTopology(5, ops, "LINEAR_5Q");
  const routed = simulateCircuitTimeline(5, rep.routedOps).at(-1).rawState;
  assert.ok(rep.insertedSwaps > 0);
  assert.ok(Math.abs(stateFidelity(ideal, routed) - 1.0) < 1e-7);
});

test("JS Pulse Engine: Resonant square pi-pulse inverts |0> to |1>", () => {
  const traj = simulateMicrowavePulse({
    shape: "square",
    durationNs: 40,
    amplitude: Math.PI / 40,
    detuning: 0,
    t1Ns: 0,
    t2Ns: 0,
  });
  assert.ok(Math.abs(traj.p1.at(-1) - 1.0) < 1e-4);
});

test("JS Algorithms: Grover, BB84, QEC, ZNE, Ab-initio VQE, QAOA & QML", () => {
  const grover = runGroverTimeline(4, 11, 3);
  assert.ok(grover.steps[3].targetProb > 0.95);

  const safeQkd = simulateBB84Protocol({ numPhotons: 300, eavesdropRate: 0, channelNoise: 0 });
  assert.equal(safeQkd.alarm, false);
  const otp = otpEncryptDecrypt("量子视界开源测试", safeQkd.finalKey);
  assert.equal(otp.decrypted, "量子视界开源测试");

  const qec = runThreeQubitQEC({ errorType: "phase_flip", corruptedQubit: 2 });
  assert.equal(qec.diagnosedQubit, 2);
  assert.ok(Math.abs(qec.recoveredFidelity - 1.0) < 1e-7);

  const zne = runZneExtrapolation(0.025);
  assert.ok(Math.abs(zne.mitigated - 1.0) < Math.abs(zne.unmitigated - 1.0));

  const vqe = solveVqeH2(0.741);
  assert.equal(vqe.chemicalAccuracy, true);
  assert.ok(Math.abs(vqe.vqeEnergy - -1.13727) < 0.001);

  const qaoa = solveQaoaMaxCut(4, [[0, 1], [1, 2], [2, 3], [3, 0]], 14);
  assert.equal(qaoa.exactMaxCut, 4);
  assert.ok(qaoa.approxRatio > 0.74);

  const vqc = new BrowserVQC(2);
  const xor = [[-0.6, -0.6, 1], [0.6, 0.6, 1], [-0.6, 0.6, -1], [0.6, -0.6, -1]];
  let last = null;
  for (let e = 0; e < 18; e++) last = vqc.stepEpoch(xor, 0.45);
  assert.ok(last.accuracy >= 0.75);
});

test("UI Integrity: Every DOM #id referenced in app.mjs exists in web/index.html", () => {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
  const html = fs.readFileSync(path.join(root, "web", "index.html"), "utf8");
  const appJs = fs.readFileSync(path.join(root, "web", "js", "app.mjs"), "utf8");

  const htmlIds = new Set([...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]));
  const referencedIds = [
    ...[...appJs.matchAll(/\$\("#([a-zA-Z0-9_-]+)"\)/g)].map((m) => m[1]),
    ...[...appJs.matchAll(/"#((?:btn|sel|rng|val|lbl|txt|inp|bloch|chart|canvas|lab)[a-zA-Z0-9_-]*)"/g)].map((m) => m[1]),
  ];

  assert.ok(referencedIds.length >= 50);
  for (const id of referencedIds) {
    assert.ok(htmlIds.has(id), `Missing DOM id="#${id}" in web/index.html`);
  }
});

test("Enterprise Browser Sim: 100Q Stabilizer, Steane [[7,1,3]], Shor [[9,1,3]] & Portfolio QUBO", () => {
  const stab = new BrowserStabilizerTableau(100);
  stab.h(0);
  for (let i = 0; i < 99; i++) stab.cx(i, i + 1);
  const b0 = stab.measure(0);
  const b99 = stab.measure(99);
  assert.equal(b0, b99);

  for (const pauli of ["X", "Y", "Z"]) {
    const st7 = localEvaluateSteaneOrShor({ code: "steane7", logical_state: "+", pauli, corrupted_qubit: 5 });
    assert.equal(st7.logical_preserved, true);
    const sh9 = localEvaluateSteaneOrShor({ code: "shor9", logical_state: "-", pauli, corrupted_qubit: 7 });
    assert.equal(sh9.logical_preserved, true);
  }

  const port = localPortfolioSolve(3, 0.65);
  assert.equal(port.quantum_pick_matches_exact, true);
  assert.equal(port.selected_asset_indices.length, 3);
});
