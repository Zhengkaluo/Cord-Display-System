(() => {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function createGrain() {
    const grain = document.createElement("canvas");
    grain.width = grain.height = 240;
    const grainContext = grain.getContext("2d");
    let seed = 18713;
    function randomGrain() {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    for (let dot = 0; dot < 7800; dot++) {
      grainContext.fillStyle = dot % 4 ? "rgba(63,28,11,.10)" : "rgba(255,242,208,.29)";
      const size = 0.34 + randomGrain() * 1.34;
      grainContext.fillRect(randomGrain() * 240, randomGrain() * 240, size, size * 0.8);
    }
    return grain;
  }

  let grain;
  const patterns = new WeakMap();

  const snow = ["#fff3d5", "#edddbc", "#c9ad83"];
  const red = ["#bf6045", "#a84431", "#743a2a"];
  const moss = ["#8d9563", "#666f4b", "#44503a"];
  const cream = "#f9e7c0";
  const coal = "#55372a";
  const paths = new Map();

  function shape(outline) {
    let path = paths.get(outline);
    if (!path) paths.set(outline, path = new Path2D(outline));
    return path;
  }

  function wash(ctx, outline, palette, axis = [76, 36, 165, 203]) {
    const path = shape(outline);
    const gradient = ctx.createLinearGradient(...axis);
    palette.forEach((color, i) => gradient.addColorStop(i / (palette.length - 1), color));
    ctx.fillStyle = gradient;
    ctx.fill(path);
    if (!patterns.has(ctx)) {
      grain = grain || createGrain();
      patterns.set(ctx, ctx.createPattern(grain, "repeat"));
    }
    ctx.fillStyle = patterns.get(ctx);
    ctx.fill(path);
  }

  function mark(ctx, outline, color, width) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.stroke(shape(outline));
  }

  function spot(ctx, x, y, width, height, color) {
    ctx.beginPath();
    ctx.ellipse(x, y, width, height, 0, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  }

  function snowman(ctx, arm) {
    mark(ctx, "M151 134 Q169 128 185 122 M177 125 l2 -10 M181 124 l8 3", "#805538", 4.8);
    ctx.save();
    ctx.translate(90, 137);
    ctx.rotate(arm);
    mark(ctx, "M4 0 Q-13 -3 -32 -17", "#895c3c", 5.2);
    wash(ctx, "M-27 -17 Q-24 -21 -28 -24 L-33 -24 Q-31 -32 -38 -34 Q-47 -36 -48 -26 Q-51 -19 -45 -14 Q-39 -10 -34 -13Z", red, [-49, -37, -26, -11]);
    mark(ctx, "M-32 -13 l6 -8", cream, 2);
    ctx.restore();
    wash(ctx, "M124 106 C151 106 173 131 173 163 C175 196 154 210 122 209 C93 211 69 197 70 165 C69 133 92 108 124 106Z", snow, [85, 119, 163, 203]);
    wash(ctx, "M119 51 C139 49 156 63 159 84 C161 105 145 120 122 121 C102 123 83 109 82 89 C80 68 97 51 119 51Z", snow, [88, 51, 157, 117]);
    wash(ctx, "M86 66 Q83 44 97 34 Q107 26 120 30 C136 30 145 41 154 62 Q126 57 86 66Z", red);
    wash(ctx, "M84 60 Q112 47 151 54 Q157 56 155 66 C146 70 109 62 87 72 Q81 72 84 60Z", red);
    spot(ctx, 96, 32, 9, 8.4, cream);
    mark(ctx, "M91 61 l2 5 m7 -7 l1 5 m7 -7 l1 5 m7 -5 l1 5", "rgba(255,222,171,.49)", 1.6);
    wash(ctx, "M83 106 Q115 123 156 104 Q163 108 160 119 Q132 135 91 126 Q83 124 83 106Z", moss);
    wash(ctx, "M140 122 Q151 118 155 124 Q160 141 156 163 L151 160 L148 165 L144 162 L140 165 Q144 144 140 122Z", moss);
    mark(ctx, "M146 130 Q151 146 148 157", "rgba(244,223,169,.62)", 2.2);
    spot(ctx, 107, 83, 2.4, 2.7, coal);
    spot(ctx, 128, 81, 2.4, 2.6, coal);
    wash(ctx, "M119 86 Q124 87 138 90 Q132 95 120 94 Q115 91 119 86Z", ["#e0a057", "#b55b31"], [119, 86, 137, 94]);
    mark(ctx, "M110 97 Q118 104 126 98", coal, 1.8);
    spot(ctx, 103, 94, 4.6, 2.5, "rgba(192,105,77,.37)");
    spot(ctx, 117, 149, 3.2, 3.4, coal);
    spot(ctx, 118, 169, 3.2, 3.4, coal);
  }

  const smooth = (value) => {
    const t = Math.min(1, Math.max(0, value));
    return t * t * (3 - 2 * t);
  };

  function wavePose(elapsed) {
    const raised = smooth(elapsed / 0.44) * (1 - smooth((elapsed - 2.24) / 0.5));
    const swing = Math.cos((elapsed - 0.44) * Math.PI * 2 / 0.88);
    return {
      arm: -0.23 + raised * (0.59 + 0.32 * swing),
      lean: raised * (-0.041 + 0.022 * swing),
    };
  }

  function draw(ctx, arm, lean, opacity = 1, entry = 0) {
    ctx.setTransform(2, 0, 0, 2, 0, 0);
    ctx.clearRect(0, 0, 240, 240);
    ctx.save();
    ctx.globalAlpha = opacity;
    ctx.translate(0, entry);
    spot(ctx, 122, 212, 47, 5.8, "rgba(60,35,18,.16)");
    ctx.translate(120, 207);
    ctx.rotate(lean);
    ctx.translate(-120, -207);
    snowman(ctx, arm);
    ctx.restore();
  }

  function createActor(stage) {
    const canvas = stage.querySelector("canvas");
    const context = canvas.getContext("2d");
    let frame = 0;

    function hide() {
      window.cancelAnimationFrame(frame);
      canvas.hidden = true;
    }

    return {
      layout({ position, size }) {
        stage.dataset.snowmanPosition = position;
        stage.dataset.snowmanSize = size;
      },
      pose() {
        window.cancelAnimationFrame(frame);
        draw(context, wavePose(0).arm, 0);
        canvas.hidden = false;
      },
      wave() {
        window.cancelAnimationFrame(frame);
        const animateBody = !reducedMotion.matches;
        const start = performance.now();
        function animate(now) {
          const elapsed = (now - start) / 1000;
          if (elapsed >= 3.06) {
            hide();
            return;
          }
          const pose = wavePose(elapsed);
          const enter = animateBody ? smooth(elapsed / 0.35) : 1;
          const leave = animateBody ? smooth((elapsed - 2.65) / 0.4) : 0;
          draw(context, pose.arm, animateBody ? pose.lean : 0, enter * (1 - leave), 25 * (1 - enter + leave));
          canvas.hidden = false;
          frame = window.requestAnimationFrame(animate);
        }
        frame = window.requestAnimationFrame(animate);
      },
      hide,
    };
  }

  function createDisplay(stage) {
    const actor = createActor(stage);
    let timer = 0;
    let settings;
    let sceneActive = false;
    let signature;

    function canAppear() {
      return sceneActive && settings?.enabled && !document.hidden && !reducedMotion.matches;
    }

    function schedule() {
      window.clearInterval(timer);
      actor.hide();
      if (canAppear()) {
        timer = window.setInterval(() => {
          if (canAppear()) actor.wave();
        }, settings.interval * 1000);
      }
    }

    document.addEventListener("visibilitychange", schedule);
    reducedMotion.addEventListener("change", schedule);
    return {
      sync(options, active) {
        const next = JSON.stringify([options, active]);
        if (next === signature) return;
        signature = next;
        settings = options;
        sceneActive = active;
        if (settings) actor.layout(settings);
        schedule();
      },
    };
  }

  function createEditor(panel, postJSON) {
    const form = panel.querySelector("form");
    const fields = form.querySelector("fieldset");
    const trial = form.querySelector("[data-snowman-demo]");
    const message = form.querySelector("[role=status]");
    const sample = panel.querySelector(".snowman-sample");
    const previewCover = sample.querySelector("[data-snowman-cover]");
    const previewTrack = sample.querySelector("[data-snowman-track]");
    const previewArtist = sample.querySelector("[data-snowman-artist]");
    const actor = createActor(sample.querySelector("[data-snowman-stage]"));
    let saved;
    let dirty = false;
    let saving = false;

    function optionsFromForm() {
      return {
        enabled: form.elements.enabled.checked,
        position: form.elements.position.value,
        size: form.elements.size.value,
        interval: Number(form.elements.interval.value),
      };
    }

    function previewOptions() {
      const options = optionsFromForm();
      actor.layout(options);
      trial.disabled = !options.enabled;
      if (options.enabled) actor.pose();
      else actor.hide();
    }

    function showSavedOptions() {
      const options = saved.options;
      form.elements.enabled.checked = options.enabled;
      form.elements.position.value = options.position;
      form.elements.size.value = options.size;
      form.elements.interval.value = String(options.interval);
      fields.disabled = false;
      previewOptions();
    }

    function sync(state) {
      const options = state.config?.snowman;
      if (!options || (saved && state.revision < saved.revision)) return;
      const changed = !saved || JSON.stringify(saved.options) !== JSON.stringify(options);
      saved = { revision: state.revision, options };
      if (changed && !dirty && !saving) showSavedOptions();

      const cover = (state.config.visual_mode === "image" ? state.config.visual_url : state.track?.cover_url) || "";
      if (cover && previewCover.getAttribute("src") !== cover) previewCover.src = cover;
      if (!cover) previewCover.removeAttribute("src");
      previewCover.hidden = !cover;
      previewTrack.textContent = state.track?.title || "正在播放";
      previewArtist.textContent = state.track?.artist || "";
      sample.classList.toggle("is-bright", state.config.right_bg_variant === "bright");
    }

    trial.addEventListener("click", actor.wave);
    form.addEventListener("change", () => {
      dirty = true;
      message.textContent = "";
      previewOptions();
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (saving || !saved) return;
      const options = optionsFromForm();
      saving = true;
      fields.disabled = true;
      message.textContent = "正在保存…";
      try {
        sync(await postJSON("/api/snowman", options));
        dirty = false;
        showSavedOptions();
        message.textContent = "围巾雪人设置已保存。";
      } catch (error) {
        message.textContent = error.message;
      } finally {
        saving = false;
        fields.disabled = false;
      }
    });
    return { sync };
  }

  window.CORDSnowman = { createDisplay, createEditor };
})();
