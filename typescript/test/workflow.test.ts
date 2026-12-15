import { describe, expect, it } from "vitest";

import { WorkflowClient, batch, describe as describeOp, BriaAdapter } from "../src/index.js";
import type { Driver } from "../src/index.js";

/** Records each op call and returns a real-ish v2 response shape. No network. */
class FakeDriver implements Driver {
  calls: [string, Record<string, unknown>][] = [];
  async runOp(op: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    this.calls.push([op, { ...payload }]);
    switch (op) {
      case "remove_background":
        return { result_url: "https://cdn/cut.png" };
      case "text_to_image":
        return { result_url: "https://cdn/t2i.png", seed: payload.seed ?? 42 };
      case "replace_background":
        return { image_url: `https://cdn/bg_${payload.seed}.png`, seed: payload.seed };
      case "expand_image":
        return { result_url: "https://cdn/exp.png" };
      case "virtual_tryon":
        return { result_url: "https://cdn/tryon.png" };
      default:
        return { result_url: "https://cdn/x.png" };
    }
  }
}

function make(): { wf: WorkflowClient; driver: FakeDriver } {
  const driver = new FakeDriver();
  return { wf: new WorkflowClient(driver), driver };
}

describe("edge contract", () => {
  it("maps a single input to the image field, url only", async () => {
    const { wf, driver } = make();
    const arts = await wf.source("https://in/shoe.jpg").removeBackground().collect();
    expect(driver.calls[0]).toEqual(["remove_background", { image: "https://in/shoe.jpg" }]);
    expect(arts[0]!.url).toBe("https://cdn/cut.png");
    expect(arts[0]!.kind).toBe("image");
  });

  it("chains a result url into the next op", async () => {
    const { wf, driver } = make();
    await wf.source("https://in/shoe.jpg").removeBackground().expand().collect();
    expect(driver.calls[1]).toEqual(["expand_image", { image: "https://cdn/cut.png" }]);
  });

  it("sends merge inputs to distinct wire fields (garment is an array)", async () => {
    const { wf, driver } = make();
    const garment = wf.source("https://in/dress.jpg");
    await wf.source("https://in/person.jpg").virtualTryon(garment).collect();
    expect(driver.calls[0]![1]).toEqual({
      person_image: "https://in/person.jpg",
      garment_images: ["https://in/dress.jpg"],
    });
  });
});

describe("seed carry", () => {
  it("carries the input's seed into an op that accepts it", async () => {
    const { wf, driver } = make();
    await wf.generate().withSeed(42).expand().collect();
    const exp = driver.calls.find((c) => c[0] === "expand_image")![1];
    expect(exp.seed).toBe(42);
  });

  it("freshSeed() opts out of the carry", async () => {
    const { wf, driver } = make();
    await wf.generate().withSeed(42).expand().freshSeed().collect();
    const exp = driver.calls.find((c) => c[0] === "expand_image")![1];
    expect("seed" in exp).toBe(false);
  });
});

describe("fan-out & dedupe", () => {
  it("times(n) default sends no seed and does not dedupe branches", async () => {
    const { wf, driver } = make();
    await wf
      .source("https://in/x.jpg")
      .removeBackground()
      .replaceBackground({ prompt: "s" })
      .times(3)
      .collect();
    const gens = driver.calls.filter((c) => c[0] === "replace_background");
    expect(gens.length).toBe(3);
    expect(gens.every((c) => !("seed" in c[1]))).toBe(true);
    expect(driver.calls.filter((c) => c[0] === "remove_background").length).toBe(1);
  });

  it("times(n, {seed:'random'}) gives distinct seeds", async () => {
    const { wf, driver } = make();
    await wf
      .source("https://in/x.jpg")
      .removeBackground()
      .replaceBackground({ prompt: "s" })
      .times(3, { seed: "random" })
      .collect();
    const seeds = driver.calls.filter((c) => c[0] === "replace_background").map((c) => c[1].seed);
    expect(new Set(seeds).size).toBe(3);
  });

  it("batch() dedupes a shared prefix in one run", async () => {
    const { wf, driver } = make();
    const cut = wf.source("https://in/shoe.jpg").removeBackground();
    await batch(
      cut.replaceBackground({ prompt: "a" }),
      cut.replaceBackground({ prompt: "b" }),
    ).collect();
    expect(driver.calls.filter((c) => c[0] === "remove_background").length).toBe(1);
  });
});

describe("replace background", () => {
  it("generateBackground() is an alias of replaceBackground()", async () => {
    const { wf, driver } = make();
    const cut = wf.source("https://in/x.jpg").removeBackground();
    await batch(
      cut.generateBackground({ prompt: "s" }),
      cut.replaceBackground({ prompt: "s" }),
    ).collect();
    expect(driver.calls.map((c) => c[0])).toEqual(["remove_background", "replace_background"]);
  });
});

describe("build-time validation", () => {
  it("rejects an unknown param", () => {
    const { wf } = make();
    // @ts-expect-error typo'd param
    expect(() => wf.source("https://in/x.jpg").expand({ aspact_ratio: "16:9" })).toThrow(
      /unexpected param/,
    );
  });

  it("rejects feeding an image into a video op", () => {
    const { wf } = make();
    expect(() => wf.source("https://in/x.jpg").removeBackground().removeVideoBackground()).toThrow(
      /expects a 'video'/,
    );
  });
});

describe("introspection", () => {
  it("describe() lists inputs and params", () => {
    const text = describeOp("virtual_tryon");
    expect(text).toContain("model (image)");
    expect(text).toContain("garment (image)");
    expect(text).toContain("instruction");
  });

  it("progress callback fires per op", async () => {
    const { wf } = make();
    const events: [string, string][] = [];
    await wf
      .source("https://in/x.jpg")
      .removeBackground()
      .collect({ progress: (state, node) => events.push([state, node.op]) });
    expect(events).toContainEqual(["start", "remove_background"]);
    expect(events).toContainEqual(["done", "remove_background"]);
  });
});

describe("bria adapter", () => {
  it("submits to the mapped endpoint and polls", async () => {
    const submitted: [string, Record<string, unknown>][] = [];
    const fakeClient = {
      submit: async (endpoint: string, payload: Record<string, unknown>) => {
        submitted.push([endpoint, payload]);
        return { requestId: "rid-1" };
      },
      poll: async () => ({ result: { url: "https://cdn/out.png", seed: 7 } }),
    };
    const wf = new WorkflowClient(new BriaAdapter(fakeClient as any));
    const arts = await wf.source("https://in/x.jpg").removeBackground().collect();
    expect(submitted[0]![0]).toBe("image/edit/remove_background");
    expect(submitted[0]![1]).toEqual({ image: "https://in/x.jpg" });
    expect(arts[0]!.url).toBe("https://cdn/out.png");
    expect(arts[0]!.meta.seed).toBe(7);
  });

  it("posts replaceBackground() to its endpoint", async () => {
    const submitted: [string, Record<string, unknown>][] = [];
    const fakeClient = {
      submit: async (endpoint: string, payload: Record<string, unknown>) => {
        submitted.push([endpoint, payload]);
        return { requestId: "rid-1" };
      },
      poll: async () => ({ result: { url: "https://cdn/out.png" } }),
    };
    const wf = new WorkflowClient(new BriaAdapter(fakeClient as any));
    await wf.source("https://in/x.jpg").replaceBackground({ prompt: "studio" }).collect();
    expect(submitted[0]).toEqual([
      "image/edit/replace_background",
      { image: "https://in/x.jpg", prompt: "studio" },
    ]);
  });
});
