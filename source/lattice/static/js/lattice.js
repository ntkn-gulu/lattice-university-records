/* ==========================================================================
   Lattice · page behaviour
   - Shared: theme toggle, toasts, JSON POST with the CSRF header, reveal,
     pointer-reactive dot grid, isometric role illustration
   - Login: the "lattice of locked doors" (default-deny, drawn): glowing keys,
     sparks on refusal, locks that watch the pointer, a cycling headline word,
     and an unlock cascade on a successful sign-in
   - Gradebook: inline grade editing; the server decides, the page reports
   The page never makes an access decision: it only shows what the server
   answered. Text from the server is always inserted with textContent.
   ========================================================================== */
(function ()
{
    "use strict";

    const A = window.anime;
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const finePointer = window.matchMedia("(pointer: fine)").matches;
    const ANIM = !!A && !reduceMotion;

    const $ = (sel, root = document) => root.querySelector(sel);
    const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
    const SVG_NS = "http://www.w3.org/2000/svg";
    const sleep = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));
    const random = (min, max) => min + Math.random() * (max - min);

    function el(tag, className, text)
    {
        const node = document.createElement(tag);
        if (className)
        {
            node.className = className;
        }
        if (text !== undefined)
        {
            node.textContent = text;
        }
        return node;
    }

    function svgEl(tag, attrs)
    {
        const node = document.createElementNS(SVG_NS, tag);
        for (const [key, value] of Object.entries(attrs || {}))
        {
            node.setAttribute(key, value);
        }
        return node;
    }

    function cssVar(name)
    {
        return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    }

    /* ---------- theme ------------------------------------------------------ */
    function initTheme()
    {
        for (const button of $$("[data-theme-toggle]"))
        {
            button.addEventListener("click", () =>
            {
                const root = document.documentElement;
                const dark = root.getAttribute("data-theme") !== "dark";
                if (dark)
                {
                    root.setAttribute("data-theme", "dark");
                }
                else
                {
                    root.removeAttribute("data-theme");
                }
                try
                {
                    localStorage.setItem("lattice-theme", dark ? "dark" : "light");
                }
                catch (error)
                {
                    // Not saved; the choice still works for this page.
                }
            });
        }
    }

    /* ---------- motion helpers -------------------------------------------- */
    function shake(target)
    {
        if (!ANIM || !target)
        {
            return;
        }
        A.animate(target, { translateX: [0, -7, 6, -4, 3, 0], duration: 420, ease: "outQuad" });
    }

    function rattle(target)
    {
        if (!ANIM || !target)
        {
            return;
        }
        A.animate(target, { rotate: [0, -14, 11, -7, 4, 0], duration: 560, ease: "outQuad" });
    }

    function popIn(target)
    {
        if (!ANIM || !target)
        {
            return;
        }
        A.animate(target, { opacity: [0, 1], scale: [0.4, 1], duration: 700,
                            ease: A.spring({ stiffness: 260, damping: 14 }) });
    }

    function countTo(node, from, to, decimals)
    {
        if (!ANIM)
        {
            node.textContent = to.toFixed(decimals);
            return;
        }
        const state = { value: from };
        A.animate(state, {
            value: [from, to],
            duration: 700,
            ease: "outExpo",
            onUpdate: () => { node.textContent = state.value.toFixed(decimals); },
        });
    }

    function reveal()
    {
        const items = $$("[data-reveal]");
        if (!ANIM || items.length === 0)
        {
            return;
        }
        A.animate(items, { opacity: [0, 1], translateY: [14, 0], duration: 650, ease: "outExpo",
                           delay: A.stagger(60) });
    }

    /* Text scramble: letters shuffle, then settle from left to right. */
    const SCRAMBLE_CHARS = "abcdefghijklmnopqrstuvwxyz#%&*/<>";

    function scramble(node, target, duration = 650)
    {
        // A newer scramble on the same node cancels the older one.
        const run = (Number(node.dataset.scrambleRun || 0) + 1);
        node.dataset.scrambleRun = String(run);
        return new Promise((resolve) =>
        {
            if (!ANIM)
            {
                node.textContent = target;
                resolve();
                return;
            }
            const start = performance.now();
            const step = (now) =>
            {
                if (node.dataset.scrambleRun !== String(run))
                {
                    resolve();
                    return;
                }
                const progress = Math.min(1, (now - start) / duration);
                let text = "";
                for (let i = 0; i < target.length; i++)
                {
                    const settled = progress >= (i + 1) / (target.length + 1);
                    text += settled ? target[i]
                                    : SCRAMBLE_CHARS[Math.floor(Math.random() * SCRAMBLE_CHARS.length)];
                }
                node.textContent = text;
                if (progress < 1)
                {
                    window.requestAnimationFrame(step);
                }
                else
                {
                    node.textContent = target;
                    resolve();
                }
            };
            window.requestAnimationFrame(step);
        });
    }

    /* ---------- toasts ----------------------------------------------------- */
    const ICONS = {
        ok:  '<svg class="icon icon-lg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></svg>',
        bad: '<svg class="icon icon-lg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>',
    };

    function toast(kind, title, sub)
    {
        let stack = $(".toasts");
        if (!stack)
        {
            stack = el("div", "toasts");
            stack.setAttribute("aria-live", "polite");
            document.body.append(stack);
        }
        const box = el("div", `toast toast-${kind}`);
        box.setAttribute("role", kind === "bad" ? "alert" : "status");
        box.insertAdjacentHTML("afterbegin", ICONS[kind]);           // fixed markup, no user text
        box.append(el("div", "toast-title", title));
        box.append(el("div", "toast-sub", sub));
        const timer = el("div", "toast-timer");
        box.append(timer);
        stack.append(box);

        const life = kind === "bad" ? 6500 : 4500;
        const close = () =>
        {
            if (ANIM)
            {
                A.animate(box, { opacity: 0, translateX: 24, duration: 300, ease: "inQuad",
                                 onComplete: () => box.remove() });
            }
            else
            {
                box.remove();
            }
        };
        if (ANIM)
        {
            A.animate(box, { opacity: [0, 1], translateY: [18, 0], duration: 500, ease: "outExpo" });
            A.animate(timer, { scaleX: [1, 0], duration: life, ease: "linear", onComplete: close });
            if (kind === "bad")
            {
                rattle(box.querySelector(".icon"));
            }
        }
        else
        {
            window.setTimeout(close, life);
        }
    }

    /* ---------- JSON POST with the CSRF header ------------------------------ */
    async function postJson(url, data)
    {
        const token = $('meta[name="csrf-token"]');
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-CSRF-Token": token ? token.content : "",
            },
            body: JSON.stringify(data),
        });
        let body = {};
        try
        {
            body = await response.json();
        }
        catch (error)
        {
            body = {};
        }
        return { status: response.status, ok: response.ok, body: body };
    }

    /* ======================================================================
       Pointer-reactive dot grid
       The CSS draws the static dots; this canvas only redraws the few dots
       near the pointer, a little bigger and darker, like a magnetic field.
       ====================================================================== */
    function initDotField()
    {
        if (!ANIM || !finePointer)
        {
            return;
        }
        const GRID = 24;
        const OFFSET = 11;                                     // dot centre inside each 24px tile
        const RADIUS = 130;
        const canvas = el("canvas", "dot-field");
        canvas.setAttribute("aria-hidden", "true");
        document.body.prepend(canvas);
        const ctx = canvas.getContext("2d");
        let pointer = null;
        let queued = false;

        const resize = () =>
        {
            const ratio = window.devicePixelRatio || 1;
            canvas.width = window.innerWidth * ratio;
            canvas.height = window.innerHeight * ratio;
            ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
            draw();
        };

        const draw = () =>
        {
            queued = false;
            ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
            if (!pointer)
            {
                return;
            }
            const ink = cssVar("--ink") || "#101014";
            const sx = window.scrollX;
            const sy = window.scrollY;
            const firstCol = Math.floor((pointer.x + sx - RADIUS - OFFSET) / GRID);
            const lastCol = Math.ceil((pointer.x + sx + RADIUS - OFFSET) / GRID);
            const firstRow = Math.floor((pointer.y + sy - RADIUS - OFFSET) / GRID);
            const lastRow = Math.ceil((pointer.y + sy + RADIUS - OFFSET) / GRID);
            ctx.fillStyle = ink;
            for (let c = firstCol; c <= lastCol; c++)
            {
                for (let r = firstRow; r <= lastRow; r++)
                {
                    const x = c * GRID + OFFSET - sx;
                    const y = r * GRID + OFFSET - sy;
                    const distance = Math.hypot(x - pointer.x, y - pointer.y);
                    if (distance > RADIUS)
                    {
                        continue;
                    }
                    const strength = 1 - distance / RADIUS;
                    ctx.globalAlpha = 0.08 + 0.42 * strength * strength;
                    ctx.beginPath();
                    ctx.arc(x, y, 1 + 1.7 * strength, 0, Math.PI * 2);
                    ctx.fill();
                }
            }
            ctx.globalAlpha = 1;
        };

        const queue = () =>
        {
            if (!queued)
            {
                queued = true;
                window.requestAnimationFrame(draw);
            }
        };

        window.addEventListener("pointermove", (event) =>
        {
            pointer = { x: event.clientX, y: event.clientY };
            queue();
        }, { passive: true });
        document.addEventListener("pointerleave", () => { pointer = null; queue(); });
        window.addEventListener("scroll", queue, { passive: true });
        window.addEventListener("resize", resize);
        resize();
    }

    /* ======================================================================
       Isometric role illustration (1px lines, tilts with the pointer)
       A 3 x 3 platform (the lattice) with one object per role.
       ====================================================================== */
    const ISO_SCENES = {
        student:   { boxes: [{ x: 1.1, y: 1.1, z: 0, w: 0.8, d: 0.8, h: 0.9, accent: true }] },
        lecturer:  { boxes: [{ x: 0.8, y: 0.8, z: 0, w: 1.4, d: 1.4, h: 0.16 },
                             { x: 0.9, y: 0.9, z: 0.24, w: 1.2, d: 1.2, h: 0.16 },
                             { x: 1.0, y: 1.0, z: 0.48, w: 1.0, d: 1.0, h: 0.16, accent: true }] },
        registrar: { boxes: [{ x: 0.35, y: 0.35, z: 0, w: 0.9, d: 0.9, h: 1.3 },
                             { x: 1.6, y: 0.35, z: 0, w: 0.9, d: 0.9, h: 0.75, accent: true },
                             { x: 0.35, y: 1.6, z: 0, w: 0.9, d: 0.9, h: 0.55 },
                             { x: 1.6, y: 1.6, z: 0, w: 0.9, d: 0.9, h: 1.0 }] },
        auditor:   { boxes: [{ x: 1.15, y: 1.15, z: 0, w: 0.7, d: 0.7, h: 1.0 }],
                     ring: { x: 1.5, y: 1.5, z: 1.9, r: 0.95 } },
        admin:     { boxes: [{ x: 0.5, y: 0.8, z: 0, w: 1.3, d: 1.3, h: 1.05, keyhole: true },
                             { x: 2.15, y: 0.45, z: 0, w: 0.55, d: 0.55, h: 0.55, accent: true },
                             { x: 2.15, y: 1.35, z: 0, w: 0.55, d: 0.55, h: 0.35 }] },
    };

    function isoPoint(x, y, z, scale)
    {
        return [(x - y) * scale * 0.866, (x + y) * scale * 0.5 - z * scale];
    }

    function polygon(points, className)
    {
        return svgEl("polygon", { class: className, points: points.map((p) => p.join(",")).join(" ") });
    }

    function buildIso(host)
    {
        const scene = ISO_SCENES[host.dataset.iso];
        if (!scene)
        {
            return;
        }
        const S = 34;
        const P = (x, y, z) => isoPoint(x, y, z, S);
        const svg = svgEl("svg", { "aria-hidden": "true" });
        const root = svgEl("g", { class: "iso-root" });
        svg.append(root);

        const tiles = [];
        for (let r = 0; r < 3; r++)
        {
            for (let c = 0; c < 3; c++)
            {
                const i = 0.07;
                const tile = polygon([P(c + i, r + i, 0), P(c + 1 - i, r + i, 0),
                                      P(c + 1 - i, r + 1 - i, 0), P(c + i, r + 1 - i, 0)],
                                     `iso-tile${r === 1 && c === 1 ? " iso-accent" : ""}`);
                root.append(tile);
                tiles.push(tile);
            }
        }

        const boxes = [...scene.boxes].sort((a, b) => (a.x + a.y) - (b.x + b.y) || a.z - b.z);
        const groups = [];
        for (const b of boxes)
        {
            const g = svgEl("g", { class: "iso-box" });
            const { x, y, z, w, d, h } = b;
            g.append(polygon([P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)],
                             "iso-face iso-left"));
            g.append(polygon([P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)],
                             "iso-face iso-right"));
            g.append(polygon([P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)],
                             `iso-face iso-top${b.accent ? " iso-accent" : ""}`));
            if (b.keyhole)
            {
                const [kx, ky] = P(x + w, y + d / 2, z + h * 0.55);
                g.append(svgEl("circle", { class: "iso-hole", cx: kx, cy: ky, r: 3.2 }));
                g.append(svgEl("rect", { class: "iso-hole", x: kx - 1.2, y: ky, width: 2.4, height: 8 }));
            }
            root.append(g);
            groups.push(g);
        }

        let ring = null;
        if (scene.ring)
        {
            const { x, y, z, r } = scene.ring;
            const points = [];
            for (let t = 0; t <= 48; t++)
            {
                const angle = (t / 48) * Math.PI * 2;
                points.push(P(x + r * Math.cos(angle), y + r * Math.sin(angle), z));
            }
            ring = svgEl("g");
            ring.append(svgEl("polyline", { class: "iso-ring", points: points.map((p) => p.join(",")).join(" ") }));
            const [cx, cy] = P(x, y, z);
            const [bx, by] = P(x, y, 1.0);
            ring.append(svgEl("line", { class: "iso-guide", x1: cx, y1: cy, x2: bx, y2: by }));
            ring.append(svgEl("circle", { class: "iso-dot", cx: cx, cy: cy, r: 3 }));
            root.append(ring);
        }

        host.append(svg);
        const box = root.getBBox();
        const pad = 12;
        svg.setAttribute("viewBox", `${box.x - pad} ${box.y - pad} ${box.width + pad * 2} ${box.height + pad * 2}`);

        if (!ANIM)
        {
            return;
        }
        A.animate(tiles, { opacity: [0, 1], scale: [0.6, 1], duration: 700, ease: "outExpo",
                           delay: A.stagger(40, { grid: [3, 3], from: "center" }) });
        A.animate(groups, { opacity: [0, 1], translateY: [-26, 0], duration: 900, delay: A.stagger(120, { start: 250 }),
                            ease: A.spring({ stiffness: 140, damping: 12 }) });
        if (ring)
        {
            A.animate(ring, { opacity: [0, 1], translateY: [-8, 0], duration: 900, delay: 600, ease: "outExpo" });
            A.animate(ring, { translateY: [0, -6], duration: 2200, delay: 1500, loop: true, alternate: true,
                              ease: "inOutSine" });
        }

        const head = host.closest(".page-head") || host;
        head.addEventListener("pointermove", (event) =>
        {
            const rect = head.getBoundingClientRect();
            const dx = (event.clientX - rect.left) / rect.width - 0.5;
            const dy = (event.clientY - rect.top) / rect.height - 0.5;
            A.animate(svg, { rotateY: dx * 18, rotateX: -dy * 14, duration: 600, ease: "outQuad" });
        });
        head.addEventListener("pointerleave", () =>
        {
            A.animate(svg, { rotateY: 0, rotateX: 0, duration: 1100, ease: "outElastic(1, .6)" });
        });
    }

    /* ======================================================================
       Login: a lattice of locked doors
       ====================================================================== */
    const PITCH = 72;        // distance between cell origins (3 x the 24px dot grid)
    const CELL = 40;         // cell size
    const lattice = { cells: [], loop: 0, pathLayer: null, fxLayer: null, svg: null, cols: 0, rows: 0, paused: false };

    function initLogin()
    {
        const card = $(".login-card");
        if ($(".login-error"))
        {
            shake(card);
            rattle($(".lock-badge"));
        }

        const form = $(".login-form");
        if (form)
        {
            initLoginForm(form, card);
        }

        for (const chip of $$("[data-demo-user]"))
        {
            chip.addEventListener("click", () =>
            {
                $("#username").value = chip.dataset.demoUser;
                $("#password").focus();
                if (ANIM)
                {
                    A.animate(chip, { scale: [0.92, 1], duration: 400, ease: "outBack(3)" });
                }
            });
        }

        const host = $(".stage-canvas");
        if (host)
        {
            buildLattice(host);
            let resizeTimer = 0;
            window.addEventListener("resize", () =>
            {
                window.clearTimeout(resizeTimer);
                resizeTimer = window.setTimeout(() => buildLattice(host), 250);
            });
            initLockWatch($(".stage"));
        }

        initWordCycle();
    }

    /* The headline word: locked. -> checked. -> logged. */
    let wordCycleTimer = 0;

    function initWordCycle()
    {
        const word = $("[data-cycle]");
        if (!word || !ANIM)
        {
            return;
        }
        const words = word.dataset.cycle.split("|").map((item) =>
        {
            const [text, tone] = item.split(":");
            return { text, tone };
        });
        let index = 0;
        wordCycleTimer = window.setInterval(() =>
        {
            if (lattice.paused || document.hidden)
            {
                return;
            }
            index = (index + 1) % words.length;
            setWord(words[index].text, words[index].tone);
        }, 3400);
    }

    function setWord(text, tone)
    {
        const word = $("[data-cycle]");
        if (!word)
        {
            return Promise.resolve();
        }
        word.classList.remove("bad", "info", "ok");
        word.classList.add(tone);
        return scramble(word, text);
    }

    /* Sign in with fetch so the page can play the result before moving on.
       Without JavaScript (or animation) the normal form post still works. */
    function initLoginForm(form, card)
    {
        const button = $("button[type=submit]", form);
        const label = $(".btn-label", button);

        form.addEventListener("submit", async (event) =>
        {
            if (!ANIM || !window.fetch)
            {
                button.disabled = true;
                label.textContent = "Checking…";
                return;                                        // plain form post
            }
            event.preventDefault();
            button.disabled = true;
            label.textContent = "Checking…";

            let response;
            try
            {
                response = await fetch(form.action, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "Accept": "text/html" },
                    body: new URLSearchParams(new FormData(form)),
                });
            }
            catch (error)
            {
                form.submit();
                return;
            }

            if (response.ok && response.redirected)
            {
                const oldError = $(".login-error");
                if (oldError)
                {
                    oldError.remove();
                }
                button.classList.add("is-success");
                label.textContent = "Welcome";
                await unlockCascade();
                window.location.assign(response.url);
                return;
            }
            if (response.status === 401)
            {
                showLoginError(form, card);
                refuseWave();
                button.disabled = false;
                label.textContent = "Sign in";
                $("#password").value = "";
                $("#password").focus();
                return;
            }
            form.submit();                                     // anything else: let the server page explain
        });
    }

    function showLoginError(form, card)
    {
        let box = $(".login-error");
        if (!box)
        {
            box = el("p", "login-error");
            box.setAttribute("role", "alert");
            box.insertAdjacentHTML("afterbegin",
                '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>');
            box.append(document.createTextNode(form.dataset.genericError));
            form.before(box);
            A.animate(box, { opacity: [0, 1], translateY: [-6, 0], duration: 400, ease: "outExpo" });
        }
        shake(card);
        rattle($(".lock-badge"));
    }

    function buildLattice(host)
    {
        window.clearInterval(lattice.loop);
        host.textContent = "";
        const width = host.clientWidth;
        const height = host.clientHeight;
        const TOP_RESERVE = 96;                                 // keep the brand row clear
        const cols = Math.max(1, Math.floor((width - 24) / PITCH));
        const rows = Math.max(1, Math.floor((height - TOP_RESERVE) / PITCH));
        const offsetX = Math.round((width - (cols - 1) * PITCH - CELL) / 2 / 24) * 24 + 4;
        const offsetY = TOP_RESERVE + 4;

        const svg = svgEl("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
        const pathLayer = svgEl("g");
        const cellLayer = svgEl("g");
        const fxLayer = svgEl("g");
        svg.append(pathLayer, cellLayer, fxLayer);
        host.append(svg);

        const cells = [];
        for (let r = 0; r < rows; r++)
        {
            for (let c = 0; c < cols; c++)
            {
                const x = offsetX + c * PITCH;
                const y = offsetY + r * PITCH;
                const group = svgEl("g", { class: "cell", transform: `translate(${x} ${y})` });
                const inner = svgEl("g", { class: "cell-inner" });
                inner.append(svgEl("rect", { class: "cell-box", width: CELL, height: CELL }));
                const lock = svgEl("g", { class: "cell-lockgroup" });
                lock.append(svgEl("rect", { class: "cell-lock", x: 14, y: 19, width: 12, height: 9, rx: 1.5 }));
                const shackle = svgEl("path", { class: "cell-lock cell-shackle", d: "M16.5 19v-3a3.5 3.5 0 0 1 7 0v3" });
                lock.append(shackle);
                inner.append(lock);
                group.append(inner);
                cellLayer.append(group);
                cells.push({ group, inner, lock, shackle, x, y, r, c, busy: false });
            }
        }
        Object.assign(lattice, { cells, pathLayer, fxLayer, svg, cols, rows, height });

        if (!ANIM)
        {
            // Still picture: one open door among locked ones.
            const open = cells[Math.floor(cells.length / 2)];
            if (open)
            {
                open.group.classList.add("is-open");
            }
            return;
        }

        A.utils.set(cells.map((cell) => cell.inner), { opacity: 0, scale: 0.6 });
        A.animate(cells.map((cell) => cell.inner), {
            opacity: [0, 1], scale: [0.6, 1], duration: 900, ease: "outExpo",
            delay: A.stagger(28, { grid: [cols, rows], from: "center" }),
        });

        let launched = 0;
        lattice.loop = window.setInterval(() =>
        {
            if (document.hidden || lattice.paused)
            {
                return;
            }
            const free = cells.filter((cell) => !cell.busy && cell.y < height * 0.62);
            if (free.length === 0)
            {
                return;
            }
            launched += 1;
            const target = free[Math.floor(Math.random() * free.length)];
            sendKey(target, launched % 5 === 0);              // one right key in five
        }, 600);
    }

    function sendKey(cell, isRightKey)
    {
        cell.busy = true;
        const gap = PITCH - CELL;
        const corridorY = cell.y - gap / 2;
        const corridorX = cell.x - gap / 2;
        const doorY = cell.y + CELL / 2;
        const d = `M0 ${corridorY} H${corridorX} V${doorY} H${cell.x}`;
        const kind = isRightKey ? "good" : "bad";
        const path = svgEl("path", { class: `key-path ${kind}`, d: d });
        const head = svgEl("circle", { class: `key-head ${kind}`, cx: 0, cy: 0, r: 3.4 });
        lattice.pathLayer.append(path);
        lattice.fxLayer.append(head);
        const [drawable] = A.svg.createDrawable(path);
        const motion = A.svg.createMotionPath(path);
        const travel = 900 + Math.random() * 500;

        A.animate(head, { translateX: motion.translateX, translateY: motion.translateY,
                          duration: travel, ease: "inOutQuad" });
        A.animate(drawable, {
            draw: ["0 0", "0 1"],
            duration: travel,
            ease: "inOutQuad",
            onComplete: () =>
            {
                head.remove();
                if (lattice.paused)                            // the sign-in already opened every door
                {
                    path.remove();
                    return;
                }
                if (isRightKey)
                {
                    openDoor(cell, drawable, path);
                }
                else
                {
                    refuseDoor(cell, drawable, path);
                }
            },
        });
    }

    function sparks(x, y, kind, count = 9)
    {
        const pieces = [];
        for (let i = 0; i < count; i++)
        {
            const size = random(2, 4.5);
            const piece = svgEl("rect", { class: `spark ${kind}`, x: x - size / 2, y: y - size / 2,
                                          width: size, height: size });
            lattice.fxLayer.append(piece);
            pieces.push(piece);
        }
        A.animate(pieces, {
            translateX: () => random(-34, 10),
            translateY: () => random(-30, 30),
            rotate: () => random(-180, 180),
            opacity: [1, 0],
            scale: [1, 0.3],
            duration: () => random(450, 800),
            ease: "outExpo",
            onComplete: () => pieces.forEach((piece) => piece.remove()),
        });
    }

    function openDoor(cell, drawable, path)
    {
        cell.group.classList.add("is-open");
        A.animate(cell.shackle, { translateY: [0, -3.5], duration: 650,
                                  ease: A.spring({ stiffness: 320, damping: 11 }) });
        A.animate(cell.inner, { scale: [1, 1.14, 1], duration: 600, ease: "outQuad" });
        sparks(cell.x + CELL / 2, cell.y + CELL / 2, "good", 6);
        A.animate(drawable, { draw: ["0 1", "1 1"], duration: 900, delay: 1200, ease: "inOutQuad",
                              onComplete: () => path.remove() });
        window.setTimeout(() =>
        {
            if (lattice.paused)
            {
                return;
            }
            A.animate(cell.shackle, { translateY: 0, duration: 400, ease: "inOutQuad" });
            cell.group.classList.remove("is-open");
            cell.busy = false;
        }, 2400);
    }

    function refuseDoor(cell, drawable, path)
    {
        cell.group.classList.add("is-denied");
        A.animate(cell.inner, { translateX: [0, -3, 3, -2, 2, 0], duration: 380, ease: "outQuad" });
        sparks(cell.x, cell.y + CELL / 2, "bad");
        A.animate(drawable, { draw: ["0 1", "1 1"], duration: 500, delay: 150, ease: "inQuad",
                              onComplete: () => path.remove() });
        window.setTimeout(() =>
        {
            cell.group.classList.remove("is-denied");
            cell.busy = false;
        }, 750);
    }

    /* Locks lean toward the pointer; a click on a door gets a polite "no". */
    function initLockWatch(stage)
    {
        if (!ANIM || !finePointer || !stage)
        {
            return;
        }
        let pointer = null;
        let queued = false;
        const RADIUS = 170;

        const update = () =>
        {
            queued = false;
            for (const cell of lattice.cells)
            {
                if (!pointer)
                {
                    cell.lock.style.transform = "";
                    cell.group.classList.remove("is-near");
                    continue;
                }
                const dx = pointer.x - (cell.x + CELL / 2);
                const dy = pointer.y - (cell.y + CELL / 2);
                const distance = Math.hypot(dx, dy);
                if (distance > RADIUS)
                {
                    if (cell.lock.style.transform)
                    {
                        cell.lock.style.transform = "";
                    }
                    cell.group.classList.remove("is-near");
                    continue;
                }
                const strength = 1 - distance / RADIUS;
                const angle = Math.max(-1, Math.min(1, dx / RADIUS)) * 22 * strength;
                const lift = -2.5 * strength;
                cell.lock.style.transform = `translateY(${lift}px) rotate(${angle}deg)`;   // CSSOM, allowed by the CSP
                cell.group.classList.toggle("is-near", distance < 70);
            }
        };

        stage.addEventListener("pointermove", (event) =>
        {
            const rect = lattice.svg.getBoundingClientRect();
            pointer = { x: event.clientX - rect.left, y: event.clientY - rect.top };
            if (!queued)
            {
                queued = true;
                window.requestAnimationFrame(update);
            }
        });
        stage.addEventListener("pointerleave", () =>
        {
            pointer = null;
            window.requestAnimationFrame(update);
        });
        stage.addEventListener("click", (event) =>
        {
            const rect = lattice.svg.getBoundingClientRect();
            const x = event.clientX - rect.left;
            const y = event.clientY - rect.top;
            const cell = lattice.cells.find((item) => x >= item.x && x <= item.x + CELL &&
                                                      y >= item.y && y <= item.y + CELL);
            if (!cell)
            {
                return;
            }
            cell.group.classList.add("is-denied");
            rattle(cell.lock);
            sparks(cell.x + CELL / 2, cell.y + CELL / 2, "bad", 7);
            const tip = svgEl("text", { class: "cell-tip", x: cell.x + CELL + 8, y: cell.y + CELL / 2 + 4 });
            tip.textContent = "Locked. Use the form →";
            lattice.fxLayer.append(tip);
            A.animate(tip, { opacity: [0, 1, 1, 0], translateX: [-6, 0, 0, 4], duration: 1800, ease: "outQuad",
                             onComplete: () => tip.remove() });
            window.setTimeout(() => cell.group.classList.remove("is-denied"), 700);
        });
    }

    /* Success: every door opens, in a wave from the centre. */
    async function unlockCascade()
    {
        lattice.paused = true;
        window.clearInterval(lattice.loop);
        window.clearInterval(wordCycleTimer);
        const cells = lattice.cells;
        setWord("open.", "ok");
        A.animate(cells.map((cell) => cell.shackle), {
            translateY: -3.5, duration: 700,
            delay: A.stagger(22, { grid: [lattice.cols, lattice.rows], from: "center" }),
            ease: A.spring({ stiffness: 300, damping: 12 }),
        });
        A.animate(cells.map((cell) => cell.inner), {
            scale: [1, 1.12, 1], duration: 600,
            delay: A.stagger(22, { grid: [lattice.cols, lattice.rows], from: "center" }),
            ease: "outQuad",
        });
        const order = [...cells].sort((a, b) =>
        {
            const cx = lattice.cols / 2;
            const cy = lattice.rows / 2;
            return Math.hypot(a.c - cx, a.r - cy) - Math.hypot(b.c - cx, b.r - cy);
        });
        order.forEach((cell, index) =>
        {
            window.setTimeout(() => cell.group.classList.add("is-open"), index * 8);
        });
        const center = order[0];
        if (center)
        {
            sparks(center.x + CELL / 2, center.y + CELL / 2, "good", 16);
        }
        await sleep(Math.min(1500, 450 + order.length * 8));
    }

    /* Failure: a red wave rolls across the doors. */
    function refuseWave()
    {
        if (!ANIM)
        {
            return;
        }
        const cells = lattice.cells;
        setWord("denied.", "bad");
        cells.forEach((cell) =>
        {
            const delay = (cell.c + cell.r) * 45;
            window.setTimeout(() =>
            {
                cell.group.classList.add("is-denied");
                window.setTimeout(() => cell.group.classList.remove("is-denied"), 380);
            }, delay);
        });
        A.animate(cells.map((cell) => cell.inner), {
            translateX: [0, -2.5, 2.5, 0], duration: 360,
            delay: (target, index) => (cells[index].c + cells[index].r) * 45,
            ease: "outQuad",
        });
        window.setTimeout(() =>
        {
            if (!lattice.paused)                               // not after a successful sign-in
            {
                setWord("locked.", "bad");
            }
        }, 2200);
    }

    /* ======================================================================
       Gradebook: inline grade editing
       ====================================================================== */
    const SCORE_RE = /^[0-9]{1,2}(\.[0-9]{1,2})?$/;

    function initGradebook()
    {
        const table = $("[data-gradebook]");
        if (!table)
        {
            return;
        }
        const courseCode = table.dataset.course;

        for (const button of $$("button.grade", table))
        {
            button.addEventListener("click", () => startEdit(button, courseCode));
        }

        const filter = $("[data-roster-filter]");
        if (filter)
        {
            filter.addEventListener("input", () =>
            {
                const term = filter.value.trim().toLowerCase();
                for (const row of $$("tbody tr", table))
                {
                    row.hidden = term !== "" && !row.dataset.search.includes(term);
                }
            });
        }

        for (const stat of $$("[data-count]"))
        {
            const to = parseFloat(stat.dataset.count);
            if (!Number.isNaN(to))
            {
                countTo(stat, 0, to, Number(stat.dataset.decimals || 0));
            }
        }
        const fill = $(".bar i");
        if (ANIM)
        {
            A.animate($$("tbody tr", table), { opacity: [0, 1], translateY: [8, 0], duration: 500,
                                               ease: "outExpo", delay: A.stagger(45, { start: 250 }) });
            if (fill)
            {
                A.animate(fill, { width: [0, `${fill.dataset.width}%`], duration: 1100, delay: 300, ease: "outExpo" });
            }
        }
        else if (fill)
        {
            fill.style.width = `${fill.dataset.width}%`;       // CSSOM, allowed by the CSP
        }
    }

    function startEdit(button, courseCode)
    {
        const cell = button.closest("td");
        const row = button.closest("tr");
        const oldScore = button.dataset.score;
        const input = el("input", "grade-input");
        input.type = "text";
        input.inputMode = "decimal";
        input.autocomplete = "off";
        input.value = oldScore || "";
        input.setAttribute("aria-label", `Grade for ${row.dataset.student}`);
        const hint = el("span", "grade-error");
        hint.hidden = true;

        button.hidden = true;
        cell.append(input, hint);
        input.focus();
        input.select();

        let finished = false;
        const finish = () =>
        {
            finished = true;
            input.remove();
            hint.remove();
            button.hidden = false;
        };

        const save = async () =>
        {
            const value = input.value.trim();
            if (value === (oldScore || ""))
            {
                finish();
                return;
            }
            if (!SCORE_RE.test(value) || parseFloat(value) > 10)
            {
                input.classList.add("is-invalid");
                hint.textContent = "Use a number from 0 to 10 (max 2 decimals).";
                hint.hidden = false;
                shake(input);
                return;
            }
            input.disabled = true;
            const result = await postJson(`/grades/${row.dataset.enrollment}`, { score: value });
            input.disabled = false;
            handleSaveResult(result, { button, row, input, hint, finish, oldScore, courseCode });
        };

        input.addEventListener("keydown", (event) =>
        {
            if (event.key === "Enter")
            {
                event.preventDefault();
                save();
            }
            else if (event.key === "Escape")
            {
                finish();
                button.focus();
            }
        });
        input.addEventListener("blur", () =>
        {
            if (!finished && !input.disabled && input.value.trim() === (oldScore || ""))
            {
                finish();
            }
        });
    }

    function handleSaveResult(result, ctx)
    {
        const { button, row, input, hint, finish, oldScore, courseCode } = ctx;
        const body = result.body || {};

        if (result.ok)
        {
            finish();
            const newScore = body.score;
            button.dataset.score = newScore;
            button.classList.remove("is-empty");
            const value = $(".grade-value", button);
            const from = oldScore ? parseFloat(oldScore) : 0;
            countTo(value, from, parseFloat(newScore), 2);
            button.classList.add("is-saved");
            popIn($(".grade-tick", button));
            window.setTimeout(() => button.classList.remove("is-saved"), 2200);
            const lastChange = $("[data-last-change]", row);
            if (lastChange)
            {
                lastChange.textContent = "just now";
            }
            flashRow(row, "ok");
            updateStats();
            const change = oldScore ? `${oldScore} → ${newScore}` : `new ${newScore}`;
            toast("ok", body.event === "GRADE_CREATED" ? "Grade added" : "Grade saved",
                  `${courseCode} · ${row.dataset.student} · ${change} · audit #${body.audit_id}`);
            return;
        }

        if (result.status === 400)
        {
            input.classList.add("is-invalid");
            hint.textContent = body.message || "Please check this value.";
            hint.hidden = false;
            shake(input);
            input.focus();
            return;
        }

        finish();
        flashRow(row, "bad");
        shake(button);
        if (result.status === 401)
        {
            toast("bad", "Please sign in again", "Your session has ended.");
            window.setTimeout(() => window.location.assign("/login"), 1600);
            return;
        }
        const ref = [body.audit_id ? `audit #${body.audit_id}` : null,
                     body.request_id ? `request ${body.request_id}` : null].filter(Boolean).join(" · ");
        toast("bad", "Not allowed", `${body.message || "The server refused this change."} ${ref}`.trim());
    }

    function flashRow(row, kind)
    {
        const name = kind === "ok" ? "row-flash-ok" : "row-flash-bad";
        row.classList.add(name);
        window.setTimeout(() => row.classList.remove(name), 1400);
    }

    function updateStats()
    {
        const scores = $$("button.grade").map((b) => b.dataset.score).filter(Boolean).map(parseFloat);
        const active = $$("tbody tr:not(.is-dropped)").length;
        const graded = $("[data-stat=graded]");
        const average = $("[data-stat=average]");
        if (graded)
        {
            countTo(graded, parseFloat(graded.textContent) || 0, scores.length, 0);
        }
        if (average && scores.length)
        {
            // Sum in hundredths to avoid float error, then round half up (same as the server).
            const hundredths = scores.reduce((a, b) => a + Math.round(b * 100), 0);
            const avg = Math.round(hundredths / scores.length) / 100;
            countTo(average, parseFloat(average.textContent) || 0, avg, 2);
        }
        const fill = $(".bar i");
        if (fill && active && ANIM)
        {
            A.animate(fill, { width: `${Math.round((scores.length / active) * 100)}%`, duration: 800, ease: "outExpo" });
        }
    }

    /* ======================================================================
       Forms marked data-ajax: post as JSON, show the server's answer.
       Without JavaScript the same form posts normally.
       data-success="…"  toast title on success
       data-reload       reload the page after success (fresh server state)
       data-confirm="…"  first click turns the button into a confirm button
       ====================================================================== */
    function initAjaxForms()
    {
        for (const form of $$("form[data-ajax]"))
        {
            form.addEventListener("submit", async (event) =>
            {
                event.preventDefault();
                const button = $("button[type=submit]", form);
                if (form.dataset.confirm && !button.classList.contains("is-confirming"))
                {
                    const original = button.innerHTML;
                    button.classList.add("is-confirming");
                    button.textContent = form.dataset.confirm;
                    window.setTimeout(() =>
                    {
                        button.classList.remove("is-confirming");
                        button.innerHTML = original;           // our own markup, restored as it was
                    }, 3000);
                    return;
                }
                for (const bad of $$(".is-invalid", form))
                {
                    bad.classList.remove("is-invalid");
                }
                for (const old of $$(".field-error", form))
                {
                    old.remove();
                }
                const data = {};
                for (const [key, value] of new FormData(form).entries())
                {
                    if (key !== "csrf_token")
                    {
                        data[key] = value;
                    }
                }
                button.classList.add("is-busy");
                button.disabled = true;
                let result;
                try
                {
                    result = await postJson(form.action, data);
                }
                catch (error)
                {
                    form.submit();
                    return;
                }
                button.classList.remove("is-busy", "is-confirming");
                button.disabled = false;
                handleAjaxResult(form, result);
            });
        }
    }

    function handleAjaxResult(form, result)
    {
        const body = result.body || {};
        if (result.ok)
        {
            const title = form.dataset.success || "Saved";
            const sub = body.audit_id ? `Written to the audit log · #${body.audit_id}` : "Done";
            if ("reload" in form.dataset)
            {
                // Show the toast again on the reloaded page, so it is not lost.
                try
                {
                    sessionStorage.setItem("lattice-toast", JSON.stringify({ kind: "ok", title, sub }));
                }
                catch (error)
                {
                    toast("ok", title, sub);
                }
                window.setTimeout(() => window.location.reload(), 250);
                return;
            }
            toast("ok", title, sub);
            return;
        }
        if (result.status === 400 && body.field)
        {
            const input = form.querySelector(`[name="${CSS.escape(body.field)}"]`);
            if (input)
            {
                input.classList.add("is-invalid");
                const note = el("span", "field-error", body.message || "Please check this value.");
                (input.closest(".field") || input.parentElement).append(note);
                shake(input);
                input.focus();
                return;
            }
        }
        if (result.status === 401)
        {
            toast("bad", "Please sign in again", "Your session has ended.");
            window.setTimeout(() => window.location.assign("/login"), 1600);
            return;
        }
        shake(form);
        const ref = [body.audit_id ? `audit #${body.audit_id}` : null,
                     body.request_id ? `request ${body.request_id}` : null].filter(Boolean).join(" · ");
        toast("bad", result.status === 400 ? "Please check the form" : "Not allowed",
              `${body.message || "The server refused this action."} ${ref}`.trim());
    }

    /* ======================================================================
       Audit console: chain verification and a live log
       ====================================================================== */
    function initAudit()
    {
        const verifyForm = $("[data-verify]");
        if (verifyForm)
        {
            verifyForm.addEventListener("submit", async (event) =>
            {
                event.preventDefault();
                const button = $("button", verifyForm);
                button.disabled = true;
                const status = $("[data-chain-status]");
                status.className = "chain-status muted";
                status.textContent = "Recomputing every hash in the database…";
                const result = await postJson(verifyForm.action, {});
                button.disabled = false;
                if (!result.ok)
                {
                    toast("bad", "Not allowed", result.body.message || "The server refused this action.");
                    return;
                }
                await playChain(result.body);
            });
        }

        const table = $("[data-audit-table]");
        if (!table)
        {
            return;
        }
        let lastId = Number(table.dataset.lastId || 0);
        let live = true;
        const liveLabel = $("[data-live]");
        $("[data-live-toggle]").addEventListener("click", () =>
        {
            live = !live;
            liveLabel.classList.toggle("is-paused", !live);
            liveLabel.textContent = live ? "Live" : "Paused";
        });
        for (const hash of $$(".hash", table))
        {
            scramble(hash, hash.textContent, 900);
        }

        window.setInterval(async () =>
        {
            if (!live || document.hidden)
            {
                return;
            }
            const params = new URLSearchParams(table.dataset.query || "");
            params.delete("verified");
            params.set("after", String(lastId));
            params.set("format", "json");
            let response;
            try
            {
                response = await fetch(`/audit?${params}`, {
                    credentials: "same-origin",
                    headers: { "Accept": "application/json", "X-Lattice-Poll": "1" },   // does not extend the session
                });
            }
            catch (error)
            {
                return;
            }
            if (response.status === 401 || response.status === 403)
            {
                live = false;                                  // session ended: stop polling
                liveLabel.classList.add("is-paused");
                liveLabel.textContent = "Stopped";
                toast("bad", "Live view stopped", "Your session has ended. Sign in again to continue.");
                return;
            }
            if (!response.ok)
            {
                return;
            }
            let data;
            try
            {
                data = await response.json();
            }
            catch (error)
            {
                return;
            }
            const entries = (data.entries || []).slice().reverse();     // oldest first, so the newest ends on top
            for (const entry of entries)
            {
                lastId = Math.max(lastId, entry.id);
                addLogRow(table, entry);
            }
            const total = $("[data-stat=total]");
            if (total && entries.length)
            {
                countTo(total, parseFloat(total.textContent) || 0, (parseFloat(total.textContent) || 0) + entries.length, 0);
            }
        }, 4000);
    }

    function addLogRow(table, entry)
    {
        const tbody = $("tbody", table);
        const empty = $("td.empty", tbody);
        if (empty)
        {
            empty.parentElement.remove();
        }
        const row = el("tr", "is-new");
        const cell = (className, text) => { const td = el("td", className, text); row.append(td); return td; };
        const when = new Date(entry.occurred_at);
        const pad = (n) => String(n).padStart(2, "0");
        const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
        cell("mono faint", String(entry.id));
        cell("when", `${pad(when.getDate())} ${months[when.getMonth()]} ${pad(when.getHours())}:${pad(when.getMinutes())}:${pad(when.getSeconds())}`);
        cell("mono", entry.actor_username || "—");
        cell("event", entry.event_type);
        cell("hide-sm mono muted", entry.target || "—");
        const result = cell("", "");
        result.append(el("span", `result result-${entry.result}`, entry.result));
        const details = Object.entries(entry.details || {}).filter(([k]) => k !== "ip" && k !== "method")
                                                            .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`);
        cell("hide-sm details", details.join(" · "));
        const hash = cell("hide-sm hash", "");
        hash.title = entry.row_hash;
        tbody.prepend(row);
        scramble(hash, `${entry.row_hash.slice(0, 12)}…`, 900);
        if (ANIM)
        {
            A.animate(row, { opacity: [0, 1], translateY: [-10, 0], duration: 600, ease: "outExpo" });
        }
        window.setTimeout(() => row.classList.remove("is-new"), 2500);
    }

    async function playChain(body)
    {
        const chain = $("[data-chain]");
        const status = $("[data-chain-status]");
        chain.textContent = "";
        const blocks = body.rows.map((row) =>
        {
            const block = el("i");
            block.title = `#${row.id}`;
            chain.append(block);
            return { block, ok: row.ok };
        });
        const step = Math.max(4, Math.min(18, 1600 / Math.max(1, blocks.length)));
        for (let i = 0; i < blocks.length; i++)
        {
            window.setTimeout(() =>
            {
                blocks[i].block.className = blocks[i].ok ? "ok" : "bad";
                if (ANIM && !blocks[i].ok)
                {
                    A.animate(blocks[i].block, { scale: [1.8, 1], duration: 500, ease: "outBack(3)" });
                }
            }, ANIM ? i * step : 0);
        }
        await sleep(ANIM ? blocks.length * step + 200 : 0);
        if (body.ok)
        {
            status.className = "chain-status ok";
            status.textContent = `Chain intact · ${body.checked} rows checked · this check is audit #${body.audit_id}`;
            toast("ok", "Audit chain intact", `${body.checked} rows recomputed in the database`);
        }
        else
        {
            const first = body.broken[0];
            status.className = "chain-status bad";
            status.textContent = `Chain broken at row #${first.id}: ${first.reason}. ${body.broken.length} row(s) affected.`;
            toast("bad", "Audit chain broken", `Row #${first.id}: ${first.reason}`);
            shake(chain);
        }
    }

    /* ======================================================================
       Policy page: what-if roles and the threat map
       ====================================================================== */
    const SCOPE_RANK = ["own", "enrolled_courses", "assigned_course", "enrolled_in_assigned", "any"];

    function initPolicy()
    {
        const dataNode = $("#policy-data");
        if (!dataNode)
        {
            return;
        }
        const data = JSON.parse(dataNode.textContent);
        const toggles = $$("[data-role]");
        const rows = $$("[data-matrix] tbody tr[data-permission]");
        const banner = $("[data-sod-banner]");

        const render = () =>
        {
            const selected = toggles.filter((t) => t.getAttribute("aria-pressed") === "true").map((t) => t.dataset.role);
            const conflict = data.sod.find((rule) => rule.roles.every((r) => selected.includes(r)));
            banner.hidden = !conflict;
            if (conflict)
            {
                $("[data-sod-text]").textContent =
                    `${conflict.roles.join(" + ")} cannot be held by one user. ${conflict.reason} The server refuses this assignment.`;
            }
            for (const row of rows)
            {
                const item = data.matrix.find((m) => m.permission === row.dataset.permission);
                const scopes = selected.map((r) => item.grants[r]).filter(Boolean);
                const explicit = data.explicit.some((e) => e.permission === item.permission && selected.includes(e.role));
                const cell = $("[data-result]", row);
                let text;
                let tone;
                if (conflict)
                {
                    text = "Blocked";
                    tone = "m-explicit";
                }
                else if (scopes.includes("any"))
                {
                    text = data.scopes.any;
                    tone = "m-any";
                }
                else if (scopes.length)
                {
                    const unique = [...new Set(scopes)].sort((a, b) => SCOPE_RANK.indexOf(a) - SCOPE_RANK.indexOf(b));
                    text = unique.map((s) => data.scopes[s]).join(" + ");
                    tone = "m-scope";
                }
                else
                {
                    text = explicit ? "Denied" : "—";
                    tone = explicit ? "m-explicit" : "m-deny";
                }
                const changed = cell.textContent.trim() !== text;
                cell.className = `m col-result ${tone}`;
                cell.textContent = text;
                if (changed && ANIM)
                {
                    A.animate(cell, { scale: [0.86, 1], opacity: [0.3, 1], duration: 420, ease: "outBack(2)" });
                }
            }
            for (const toggle of toggles)
            {
                const on = toggle.getAttribute("aria-pressed") === "true";
                for (const cell of $$(`[data-col="${toggle.dataset.role}"]`))
                {
                    cell.classList.toggle("is-hover", on);
                }
            }
        };

        for (const toggle of toggles)
        {
            toggle.addEventListener("click", () =>
            {
                toggle.setAttribute("aria-pressed", toggle.getAttribute("aria-pressed") === "true" ? "false" : "true");
                render();
            });
        }
        render();

        // Threat map
        const svg = $("[data-dfd]");
        const detail = $("[data-threat-detail]");
        const buttons = $$("[data-threat]");
        for (const button of buttons)
        {
            button.addEventListener("click", () =>
            {
                const active = button.getAttribute("aria-pressed") === "true";
                for (const other of buttons)
                {
                    other.setAttribute("aria-pressed", "false");
                }
                for (const part of $$("[data-k]", svg))
                {
                    part.classList.remove("is-hit");
                }
                const hint = $("[data-threat-hint]");
                if (active)
                {
                    svg.classList.remove("is-focus");
                    detail.hidden = true;
                    hint.hidden = false;
                    return;
                }
                hint.hidden = true;
                const threat = data.threats.find((t) => t.id === button.dataset.threat);
                button.setAttribute("aria-pressed", "true");
                svg.classList.add("is-focus");
                const hits = threat.nodes.map((key) => $(`[data-k="${key}"]`, svg)).filter(Boolean);
                for (const part of hits)
                {
                    part.classList.add("is-hit");
                }
                if (ANIM)
                {
                    A.animate(hits, { opacity: [0.2, 1], duration: 500, delay: A.stagger(70), ease: "outQuad" });
                }
                detail.hidden = false;
                $("[data-td-aspect]").textContent = `${threat.id} · ${threat.aspect} · STRIDE ${threat.stride} · risk ${threat.risk}`;
                $("[data-td-control]").textContent = threat.control;
                const tests = $("[data-td-tests]");
                tests.textContent = "";
                tests.append(el("span", "eyebrow", "Proved by"));
                for (const id of threat.tests)
                {
                    tests.append(el("span", "chip chip-ok mono", id));
                }
            });
        }
    }

    function showCarriedToast()
    {
        try
        {
            const saved = sessionStorage.getItem("lattice-toast");
            if (saved)
            {
                sessionStorage.removeItem("lattice-toast");
                const { kind, title, sub } = JSON.parse(saved);
                toast(kind === "bad" ? "bad" : "ok", String(title), String(sub));
            }
        }
        catch (error)
        {
            // Storage blocked or bad data: nothing to show.
        }
    }

    /* ---------- start ------------------------------------------------------ */
    initTheme();
    initDotField();
    reveal();
    initAjaxForms();
    showCarriedToast();
    for (const host of $$("[data-iso]"))
    {
        buildIso(host);
    }
    if ($("[data-count]") && document.body.dataset.page !== "gradebook")
    {
        for (const stat of $$("[data-count]"))
        {
            const to = parseFloat(stat.dataset.count);
            if (!Number.isNaN(to))
            {
                countTo(stat, 0, to, Number(stat.dataset.decimals || 0));
            }
        }
    }
    const page = document.body.dataset.page;
    if (page === "login")
    {
        initLogin();
    }
    else if (page === "gradebook")
    {
        initGradebook();
    }
    else if (page === "audit")
    {
        initAudit();
    }
    else if (page === "policy")
    {
        initPolicy();
    }
})();
