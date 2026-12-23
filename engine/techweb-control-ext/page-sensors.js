/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Tech-Web MAIN-world Sailfish OS Geolocation & Motion/Orientation Bridge */
(function () {
  if (window.__techWebSensorsHooked) return;
  window.__techWebSensorsHooked = true;

  let reqSeq = 1;
  const pending = new Map();

  window.addEventListener("message", function (ev) {
    if (ev.source !== window) return;
    const d = ev.data;
    if (!d || d.__twSensorRes !== true || typeof d.id !== "number") return;
    const cb = pending.get(d.id);
    if (cb) {
      pending.delete(d.id);
      cb(d.payload || { ok: false });
    }
  });

  function callHost(kind, params, timeoutMs) {
    return new Promise(function (resolve) {
      const id = reqSeq++;
      const timer = setTimeout(function () {
        if (pending.has(id)) {
          pending.delete(id);
          resolve({ ok: false, code: 3, message: "Timeout expired" });
        }
      }, timeoutMs || 8000);
      pending.set(id, function (payload) {
        clearTimeout(timer);
        resolve(payload);
      });
      window.postMessage({ __twSensorReq: true, id: id, kind: kind, params: params || {} }, "*");
    });
  }

  function makeGeoError(code, message) {
    return {
      code: code,
      message: String(message || "Position unavailable"),
      PERMISSION_DENIED: 1,
      POSITION_UNAVAILABLE: 2,
      TIMEOUT: 3
    };
  }

  function makeGeoPosition(p) {
    const coords = {
      latitude: Number(p.latitude),
      longitude: Number(p.longitude),
      accuracy: Number(p.accuracy || 50),
      altitude: p.altitude === null || p.altitude === undefined ? null : Number(p.altitude),
      altitudeAccuracy: p.altitudeAccuracy === null || p.altitudeAccuracy === undefined ? null : Number(p.altitudeAccuracy),
      heading: p.heading === null || p.heading === undefined ? null : Number(p.heading),
      speed: p.speed === null || p.speed === undefined ? null : Number(p.speed)
    };
    return {
      coords: coords,
      timestamp: Number(p.timestamp || Date.now()),
      toJSON: function () { return { coords: coords, timestamp: this.timestamp }; }
    };
  }

  async function isGeoGranted() {
    try {
      if (navigator.permissions && navigator.permissions.query) {
        const st = await navigator.permissions.query({ name: "geolocation" });
        return st && st.state === "granted";
      }
    } catch (e) {}
    return false;
  }

  // 1. Sailfish OS GeoClue Geolocation bridge (only activates AFTER Chromium's real permission prompt grants access)
  if (window.isSecureContext && navigator.geolocation) {
    const geo = navigator.geolocation;
    const geoProto = (typeof Geolocation !== "undefined" && Geolocation.prototype)
      ? Geolocation.prototype
      : Object.getPrototypeOf(geo);
    const origGet = (geoProto && typeof geoProto.getCurrentPosition === "function")
      ? geoProto.getCurrentPosition.bind(geo)
      : geo.getCurrentPosition.bind(geo);
    const origClear = (geoProto && typeof geoProto.clearWatch === "function")
      ? geoProto.clearWatch.bind(geo)
      : geo.clearWatch.bind(geo);
    const activeWatches = new Map();
    let watchSeq = 900000;

    async function fetchSailfishPosition(options) {
      const hi = !!(options && options.enableHighAccuracy);
      const userTimeout = (options && typeof options.timeout === "number" && isFinite(options.timeout))
        ? Math.max(1000, Math.min(12000, options.timeout))
        : (hi ? 6500 : 4500);
      const maxWait = Math.max(1.0, Math.min(5.5, (userTimeout - 800) / 1000.0));
      return await callHost("location", { highAccuracy: hi, maxWait: maxWait }, userTimeout + 1500);
    }

    async function getGeoPermissionStatus() {
      try {
        if (navigator.permissions && navigator.permissions.query) {
          return await navigator.permissions.query({ name: "geolocation" });
        }
      } catch (e) {}
      return null;
    }

    async function gatedGetPosition(successCb, errorCb, options) {
      if (typeof successCb !== "function") return;
      const errOut = typeof errorCb === "function" ? errorCb : function () {};

      const deliverSailfish = async function () {
        const res = await fetchSailfishPosition(options);
        if (res && res.ok && res.position) {
          successCb(makeGeoPosition(res.position));
        } else {
          errOut(makeGeoError((res && res.code) || 2, (res && res.message) || "Position unavailable"));
        }
      };

      const permStatus = await getGeoPermissionStatus();
      if (permStatus && permStatus.state === "denied") {
        errOut(makeGeoError(1, "User denied Geolocation"));
        return;
      }
      if (permStatus && permStatus.state === "granted") {
        await deliverSailfish();
        return;
      }

      // state === "prompt" (or Permissions API unavailable):
      // Trigger Chromium's genuine native Polish permission bubble WITHOUT a short timeout!
      let settled = false;
      const finishSuccess = function (pos) {
        if (settled) return;
        settled = true;
        cleanup();
        successCb(pos);
      };
      const finishError = function (err) {
        if (settled) return;
        settled = true;
        cleanup();
        errOut(err);
      };

      const onPermChange = async function () {
        if (settled || !permStatus) return;
        if (permStatus.state === "granted") {
          settled = true;
          cleanup();
          await deliverSailfish();
        } else if (permStatus.state === "denied") {
          finishError(makeGeoError(1, "User denied Geolocation"));
        }
      };

      const cleanup = function () {
        if (permStatus && permStatus.removeEventListener) {
          try { permStatus.removeEventListener("change", onPermChange); } catch (e) {}
        }
      };

      if (permStatus && permStatus.addEventListener) {
        try { permStatus.addEventListener("change", onPermChange); } catch (e) {}
      }

      origGet(
        function (nativePos) {
          finishSuccess(nativePos);
        },
        async function (nativeErr) {
          if (settled) return;
          if (nativeErr && nativeErr.code === 1) {
            finishError(nativeErr);
            return;
          }
          const granted = await isGeoGranted();
          if (!granted) {
            finishError(nativeErr || makeGeoError(1, "User denied Geolocation"));
            return;
          }
          settled = true;
          cleanup();
          await deliverSailfish();
        },
        {
          enableHighAccuracy: false,
          maximumAge: (options && typeof options.maximumAge === "number") ? options.maximumAge : 0
        }
      );
    }

    const wrappedWatch = function (successCb, errorCb, options) {
      const wid = watchSeq++;
      let stopped = false;
      let timerId = null;
      const entry = {
        stop: function () {
          stopped = true;
          if (timerId !== null) {
            clearTimeout(timerId);
            timerId = null;
          }
        }
      };
      activeWatches.set(wid, entry);

      const poll = async function () {
        if (stopped) return;
        if (document.hidden) {
          timerId = setTimeout(poll, 4000);
          return;
        }
        const granted = await isGeoGranted();
        if (!granted || stopped) {
          if (!stopped && typeof errorCb === "function") {
            errorCb(makeGeoError(1, "User denied Geolocation"));
          }
          activeWatches.delete(wid);
          return;
        }
        const res = await fetchSailfishPosition(options);
        if (stopped) return;
        if (res && res.ok && res.position) {
          try { successCb(makeGeoPosition(res.position)); } catch (e) {}
        } else if (typeof errorCb === "function") {
          try { errorCb(makeGeoError((res && res.code) || 2, (res && res.message) || "Position unavailable")); } catch (e) {}
        }
        if (!stopped) {
          timerId = setTimeout(poll, 3500);
        }
      };

      // First tick runs through Chromium's real permission gate
      gatedGetPosition(
        function (pos) {
          if (stopped) return;
          try { successCb(pos); } catch (e) {}
          if (!stopped) timerId = setTimeout(poll, 3500);
        },
        function (err) {
          if (stopped) return;
          if (typeof errorCb === "function") {
            try { errorCb(err); } catch (e) {}
          }
          if (err && err.code === 1) {
            entry.stop();
            activeWatches.delete(wid);
          } else if (!stopped) {
            timerId = setTimeout(poll, 4500);
          }
        },
        options
      );

      return wid;
    };

    const wrappedClear = function (wid) {
      const entry = activeWatches.get(wid);
      if (entry) {
        entry.stop();
        activeWatches.delete(wid);
        return;
      }
      try { origClear(wid); } catch (e) {}
    };

    const targets = geoProto ? [geoProto, geo] : [geo];
    for (let i = 0; i < targets.length; i++) {
      try {
        Object.defineProperty(targets[i], "getCurrentPosition", {
          configurable: true,
          writable: true,
          value: gatedGetPosition
        });
        Object.defineProperty(targets[i], "watchPosition", {
          configurable: true,
          writable: true,
          value: wrappedWatch
        });
        Object.defineProperty(targets[i], "clearWatch", {
          configurable: true,
          writable: true,
          value: wrappedClear
        });
      } catch (e) {}
    }

    window.addEventListener("pagehide", function () {
      activeWatches.forEach(function (entry) { entry.stop(); });
      activeWatches.clear();
    });
  }

  // 2. Sailfish OS sensorfwd Motion & Orientation bridge (only active when listeners exist AND allowed in Tech-Web settings)
  if (window.isSecureContext) {
    let oriListeners = 0;
    let motListeners = 0;
    let motionTimer = null;
    let sensorsBlocked = false;
    const SENSOR_EVENTS = {
      deviceorientation: "ori",
      deviceorientationabsolute: "ori",
      devicemotion: "mot"
    };

    function stopMotionLoop() {
      if (motionTimer !== null) {
        clearTimeout(motionTimer);
        motionTimer = null;
      }
    }

    async function motionTick() {
      motionTimer = null;
      if (sensorsBlocked || (oriListeners <= 0 && motListeners <= 0)) return;
      if (document.hidden) {
        motionTimer = setTimeout(motionTick, 1000);
        return;
      }
      const res = await callHost("motion", {}, 2000);
      if (!res || res.allowed === false) {
        sensorsBlocked = true;
        return;
      }
      if (res.ok) {
        if (oriListeners > 0 && res.orientation) {
          try {
            const o = res.orientation;
            const oev = new DeviceOrientationEvent("deviceorientation", {
              alpha: o.alpha,
              beta: o.beta,
              gamma: o.gamma,
              absolute: !!o.absolute
            });
            window.dispatchEvent(oev);
          } catch (e) {}
        }
        if (motListeners > 0 && (res.accel || res.gyro)) {
          try {
            const mev = new DeviceMotionEvent("devicemotion", {
              accelerationIncludingGravity: res.accel || { x: null, y: null, z: null },
              rotationRate: res.gyro || { alpha: null, beta: null, gamma: null },
              interval: 250
            });
            window.dispatchEvent(mev);
          } catch (e) {}
        }
      }
      if (!sensorsBlocked && (oriListeners > 0 || motListeners > 0)) {
        motionTimer = setTimeout(motionTick, 250);
      }
    }

    function maybeStartMotionLoop() {
      if (sensorsBlocked || motionTimer !== null) return;
      if (oriListeners > 0 || motListeners > 0) {
        motionTimer = setTimeout(motionTick, 50);
      }
    }

    const origAdd = window.addEventListener.bind(window);
    const origRem = window.removeEventListener.bind(window);
    window.addEventListener = function (type, listener, opts) {
      const kind = SENSOR_EVENTS[String(type || "").toLowerCase()];
      if (kind && listener) {
        if (kind === "ori") oriListeners++;
        else motListeners++;
        maybeStartMotionLoop();
      }
      return origAdd(type, listener, opts);
    };
    window.removeEventListener = function (type, listener, opts) {
      const kind = SENSOR_EVENTS[String(type || "").toLowerCase()];
      if (kind && listener) {
        if (kind === "ori") oriListeners = Math.max(0, oriListeners - 1);
        else motListeners = Math.max(0, motListeners - 1);
        if (oriListeners === 0 && motListeners === 0) stopMotionLoop();
      }
      return origRem(type, listener, opts);
    };
    origAdd("pagehide", stopMotionLoop);
  }
})();
