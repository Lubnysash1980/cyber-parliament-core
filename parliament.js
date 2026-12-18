import fs from "node:fs";
import { Seal } from "./seal.js";

const DEFAULTS = {
    levels: 7,
    coresPerLevel: 5,
    workersPerCore: 3,
    repairThreshold: 0.03,
    biasFile: "parliament_bias.json",
    timeDeviation: {
        enabled: true,
        nightFactor: 0.8,
        dayFactor: 1.2,
    },
};

export class CyberParliament {
    constructor(config = {}) {
        this.c = {
            ...DEFAULTS,
            ...config,
            timeDeviation: {
                ...DEFAULTS.timeDeviation,
                ...(config.timeDeviation || {}),
            },
        };
        this.s = new Seal();
        this.b = this._loadBias();
        this.h = [];
        this.pb = false;
    }

    _loadBias() {
        try {
            const state = JSON.parse(fs.readFileSync(this.c.biasFile, "utf8"));
            const bias = Number(state.bias);
            if (Number.isFinite(bias) && bias >= 0.2 && bias <= 5) {
                return bias;
            }
        } catch {
            // A missing or malformed state file starts with neutral bias.
        }
        return 1.0;
    }

    _saveBias() {
        const tempFile = `${this.c.biasFile}.tmp`;
        try {
            fs.writeFileSync(
                tempFile,
                JSON.stringify({ bias: this.b, logHash: this.s.logHash }, null, 2),
                { encoding: "utf8", mode: 0o600 },
            );
            fs.renameSync(tempFile, this.c.biasFile);
        } catch (error) {
            console.error("[CYBRA] Could not persist parliament bias:", error.message);
            try {
                fs.rmSync(tempFile, { force: true });
            } catch {
                // Preserve the original persistence error.
            }
        }
    }

    _worker(input, bias, id) {
        let value = 0;
        for (let index = 0; index < 20; index += 1) {
            value += Math.sin(input + id + index) * Math.cos(index);
        }
        return value * bias;
    }

    _core(input, bias, coreId) {
        const values = [];
        for (let worker = 0; worker < this.c.workersPerCore; worker += 1) {
            values.push(this._worker(input, bias, coreId * 100 + worker));
        }
        values.sort((a, b) => a - b);
        return values[Math.floor(values.length / 2)];
    }

    _level(input, bias, levelId) {
        const values = [];
        for (let core = 0; core < this.c.coresPerLevel; core += 1) {
            values.push(this._core(input, bias, levelId * 1000 + core));
        }
        values.sort((a, b) => a - b);
        return values[Math.floor(values.length / 2)];
    }

    _consensus(value) {
        const adjusted = value * (0.98 + 0.04 * Math.sin(Date.now() / 10000));
        return (value + adjusted) / 2;
    }

    _repair(previous, current) {
        if (!Number.isFinite(previous) || !Number.isFinite(current)) {
            throw new TypeError("Repair values must be finite numbers");
        }

        const change = Math.abs(current - previous) / (Math.abs(previous) || 1);
        if (change > this.c.repairThreshold) {
            this.b *= 0.97;
        } else {
            this.b *= 1.001;
        }

        this.b = Math.min(5, Math.max(0.2, this.b));
        this._saveBias();
    }

    blockSeal() {
        this.s.block();
        console.warn("[CYBRA] Seal blocked Parliament output");
    }

    blockParliament() {
        this.pb = true;
        console.warn("[CYBRA] Parliament blocked the processing pipeline");
    }

    process(input, hour = new Date().getHours()) {
        if (this.pb) {
            throw new Error("Parliament blocked");
        }

        const numericInput = Number(input);
        if (!Number.isFinite(numericInput)) {
            throw new TypeError("Input must be a finite number");
        }
        if (!Number.isInteger(hour) || hour < 0 || hour > 23) {
            throw new RangeError("Hour must be an integer from 0 to 23");
        }

        let current = numericInput;
        if (this.c.timeDeviation.enabled) {
            if (hour >= 0 && hour < 6) {
                current *= this.c.timeDeviation.nightFactor;
            } else if (hour >= 12 && hour < 18) {
                current *= this.c.timeDeviation.dayFactor;
            }
        }

        const signedLevels = [];
        for (let level = 1; level <= this.c.levels; level += 1) {
            const localValue = this._level(current, this.b, level);
            const output = this._consensus(localValue);
            const signed = this.s.sign({
                level,
                input: current,
                output,
                bias: this.b,
                hour,
            });

            signedLevels.push(signed);
            this._repair(localValue, output);
            current = output;
        }

        const lastSeal = signedLevels[signedLevels.length - 1];
        if (!lastSeal || !this.s.verify(lastSeal)) {
            this.blockSeal();
            throw new Error("Invalid seal; processing halted");
        }

        this.h.push({ timestamp: Date.now(), output: current, bias: this.b });
        if (this.h.length > 50) {
            this.h.shift();
        }

        if (Math.abs(this.b - 1.0) > this.c.repairThreshold) {
            this.blockParliament();
            throw new Error("Parliament blocked: bias drift exceeded repair threshold");
        }

        return {
            output: current,
            logHash: this.s.logHash.slice(0, 16),
            levels: signedLevels,
        };
    }

    // Route an observation, never an executable request or an approval.
    routeLedgerFeedback(packet, expectedHead, expectedCycle) {
        if (this.pb || this.s.isBlocked()) throw new Error("Parliament blocked");
        const fields = ["schema", "head", "cycle", "status_sha256", "failures",
            "lanes", "state", "runtime_dispatch", "financial_posting", "production_ready"];
        if (!packet || Object.keys(packet).length !== fields.length ||
            !fields.every(key => Object.hasOwn(packet, key)) ||
            packet.schema !== "ledger-feedback-v1" ||
            typeof expectedHead !== "string" || !/^[a-f0-9]{40}$/.test(expectedHead) ||
            packet.head !== expectedHead || packet.cycle !== expectedCycle ||
            !Number.isSafeInteger(expectedCycle) || expectedCycle < 1 ||
            typeof packet.status_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(packet.status_sha256) ||
            packet.runtime_dispatch !== false || packet.financial_posting !== false ||
            packet.production_ready !== false) throw new Error("Invalid Ledger observation");
        const { failures, lanes, state } = packet;
        const allowed = ["inventory", "qa", "integration", "autofix_fixture"];
        if (!Number.isInteger(failures) || failures < 0 || failures > 4 ||
            !Array.isArray(lanes) || lanes.length > allowed.length ||
            !lanes.every(x => allowed.includes(x)) || new Set(lanes).size !== lanes.length ||
            Boolean(lanes.length) !== Boolean(failures) ||
            state !== (failures ? "FAILED" : "TESTED")) throw new Error("Invalid repair evidence");
        const route = failures === 4 ? ["GPT", "PARLIAMENT", "MANUAL_REVIEW"] :
            failures ? ["GPT", "PARLIAMENT", "IT", "NEURO", "BINARY_FIX", "SMART_DUMP", "GPT"] :
                ["GPT", "PARLIAMENT", "IT", "QA", "SAFETY", "OPS", "GPT"];
        return { ...packet, lanes: [...lanes], route, approved: false, dispatch: false };
    }

    getStatus() {
        return {
            bias: this.b,
            historyLength: this.h.length,
            lastOutput: this.h.at(-1)?.output,
            sealBlocked: this.s.isBlocked(),
            parliamentBlocked: this.pb,
        };
    }
}
