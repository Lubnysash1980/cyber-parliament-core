import crypto from "node:crypto";

function canonicalize(value) {
    if (Array.isArray(value)) {
        return value.map(canonicalize);
    }
    if (value && typeof value === "object" && !Buffer.isBuffer(value) && !(value instanceof Uint8Array)) {
        return Object.keys(value)
            .sort()
            .reduce((result, key) => {
                result[key] = canonicalize(value[key]);
                return result;
            }, {});
    }
    return value;
}

function toBytes(data) {
    if (Buffer.isBuffer(data) || data instanceof Uint8Array) {
        return Buffer.from(data);
    }
    if (typeof data === "string") {
        return Buffer.from(data, "utf8");
    }
    return Buffer.from(JSON.stringify(canonicalize(data)), "utf8");
}

export function sha256(data) {
    return crypto.createHash("sha256").update(toBytes(data)).digest("hex");
}

export function doubleSha256(data) {
    const firstDigest = crypto.createHash("sha256").update(toBytes(data)).digest();
    return crypto.createHash("sha256").update(firstDigest).digest("hex");
}

export class Seal {
    constructor(genesis = "GENESIS") {
        this.lastHash = sha256(genesis);
        this.logHash = this.lastHash;
        this.blocked = false;
    }

    sign(data) {
        if (this.blocked) {
            throw new Error("Seal blocked");
        }

        const payload = {
            data,
            prevHash: this.lastHash,
            ts: Date.now(),
        };
        const sealHash = doubleSha256(JSON.stringify(payload));
        this.lastHash = sealHash;
        this.logHash = sha256(this.logHash + sealHash);

        return { ...payload, sealHash };
    }

    verify(seal) {
        if (!seal || typeof seal !== "object") {
            return false;
        }

        const { data, prevHash, ts, sealHash } = seal;
        if (typeof prevHash !== "string" || typeof sealHash !== "string" || !Number.isFinite(ts)) {
            return false;
        }

        const expected = doubleSha256(JSON.stringify({ data, prevHash, ts }));
        return expected === sealHash;
    }

    block() {
        this.blocked = true;
    }

    unblock() {
        this.blocked = false;
    }

    isBlocked() {
        return this.blocked;
    }
}
