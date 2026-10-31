(function () {
  "use strict";

  var state = {
    pollInterval: null,
    backupPollInterval: null,
  };

  // --------------- Helpers ---------------

  function getCookie(name) {
    var match = document.cookie.match(
      new RegExp("(?:^|; )" + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "=([^;]*)")
    );
    return match ? decodeURIComponent(match[1]) : null;
  }

  function formatBytes(bytes) {
    if (bytes == null || isNaN(bytes)) return "-";
    if (bytes === 0) return "0 B";
    var k = 1024;
    var sizes = ["B", "KB", "MB", "GB"];
    var i = Math.floor(Math.log(bytes) / Math.log(k));
    return (bytes / Math.pow(k, i)).toFixed(1) + " " + sizes[i];
  }

  function formatDate(iso) {
    if (!iso) return "-";
    try {
      return new Date(iso).toLocaleString();
    } catch (_) {
      return iso;
    }
  }

  function shortName(objectName) {
    if (!objectName) return "-";
    var parts = objectName.split("/");
    return parts[parts.length - 1];
  }

  // --------------- Toast ---------------

  function showToast(message, type) {
    type = type || "success";
    var container = document.getElementById("toast-container");
    var el = document.createElement("div");
    el.className = "toast toast-" + type;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, 3200);
  }

  // --------------- API ---------------

  function api(method, path, body) {
    var headers = {};
    var csrfToken = getCookie("csrftoken");
    if (csrfToken && method !== "GET") {
      headers["x-csrftoken"] = csrfToken;
    }
    var opts = { method: method, headers: headers, credentials: "same-origin" };
    if (body !== undefined && body !== null) {
      if (body instanceof FormData) {
        opts.body = body;
      } else {
        headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(body);
      }
    }
    return fetch(path, opts).then(function (resp) {
      if (resp.status === 401) {
        showLogin();
        return null;
      }
      return resp.json().then(function (data) {
        if (!resp.ok) {
          throw new Error(data.detail || "Request failed");
        }
        return data;
      });
    });
  }

  // --------------- Confirm dialog ---------------

  function showConfirm(message) {
    return new Promise(function (resolve) {
      var dialog = document.getElementById("confirm-dialog");
      document.getElementById("confirm-message").textContent = message;
      var okBtn = document.getElementById("confirm-ok");
      var cancelBtn = document.getElementById("confirm-cancel");

      function cleanup() {
        okBtn.removeEventListener("click", onOk);
        cancelBtn.removeEventListener("click", onCancel);
        dialog.removeEventListener("close", onClose);
        dialog.close();
      }
      function onOk() { cleanup(); resolve(true); }
      function onCancel() { cleanup(); resolve(false); }
      function onClose() { cleanup(); resolve(false); }

      okBtn.addEventListener("click", onOk);
      cancelBtn.addEventListener("click", onCancel);
      dialog.addEventListener("close", onClose);
      dialog.showModal();
    });
  }

  // --------------- Sections ---------------

  function showLogin() {
    stopPolling();
    stopBackupPoll();
    document.getElementById("login-section").classList.remove("hidden");
    document.getElementById("dashboard-section").classList.add("hidden");
    document.getElementById("login-error").textContent = "";
    document.getElementById("login-password").value = "";
    document.getElementById("login-password").focus();
  }

  function showDashboard() {
    document.getElementById("login-section").classList.add("hidden");
    document.getElementById("dashboard-section").classList.remove("hidden");
    refreshStatus();
    refreshLogs();
    loadBackups();
    startPolling();
  }

  // --------------- Auth ---------------

  function login() {
    var pw = document.getElementById("login-password").value;
    if (!pw) return;
    var errorEl = document.getElementById("login-error");
    errorEl.textContent = "";

    var fd = new FormData();
    fd.append("password", pw);

    api("POST", "/api/login", fd)
      .then(function (data) {
        if (data && data.status === "ok") {
          showDashboard();
        }
      })
      .catch(function (err) {
        errorEl.textContent = err.message || "Login failed";
      });
  }

  function logout() {
    api("POST", "/api/logout").then(function () {
      showLogin();
    }).catch(function () {
      showLogin();
    });
  }

  // --------------- Status ---------------

  function refreshStatus() {
    api("GET", "/api/status")
      .then(function (data) {
        if (!data) return;
        var dot = document.getElementById("status-indicator");
        var text = document.getElementById("status-text");
        var stateEl = document.getElementById("detail-state");
        var imageEl = document.getElementById("detail-image");
        var startedEl = document.getElementById("detail-started");

        var serverState = data.state || "unknown";
        dot.className = "status-dot";
        if (serverState === "running") {
          dot.classList.add("status-running");
          text.textContent = "Running";
        } else if (serverState === "exited" || serverState === "not_found") {
          dot.classList.add("status-exited");
          text.textContent = serverState === "not_found" ? "Not Found" : "Stopped";
        } else {
          dot.classList.add("status-starting");
          text.textContent = serverState.charAt(0).toUpperCase() + serverState.slice(1);
        }

        stateEl.textContent = serverState;
        imageEl.textContent = data.image || "-";
        startedEl.textContent = formatDate(data.started_at);

        updateControlButtons(serverState);
      })
      .catch(function () {});
  }

  function updateControlButtons(serverState) {
    var startBtn = document.getElementById("btn-start");
    var stopBtn = document.getElementById("btn-stop");
    var restartBtn = document.getElementById("btn-restart");

    var isRunning = serverState === "running";
    var isStopped = serverState === "exited" || serverState === "not_found";

    startBtn.disabled = isRunning;
    stopBtn.disabled = !isRunning;
    restartBtn.disabled = !isRunning;
  }

  // --------------- Server controls ---------------

  function startServer() {
    var btn = document.getElementById("btn-start");
    btn.disabled = true;
    api("POST", "/api/start")
      .then(function (data) {
        if (data) showToast("Server starting");
        setTimeout(refreshStatus, 2000);
      })
      .catch(function (err) {
        showToast(err.message, "error");
      })
      .finally(function () {
        setTimeout(refreshStatus, 1000);
      });
  }

  function stopServer() {
    showConfirm("Stop the Minecraft server? Players will be disconnected.").then(function (ok) {
      if (!ok) return;
      var btn = document.getElementById("btn-stop");
      btn.disabled = true;
      api("POST", "/api/stop")
        .then(function (data) {
          if (data) showToast("Server stopping");
          setTimeout(refreshStatus, 2000);
        })
        .catch(function (err) {
          showToast(err.message, "error");
        })
        .finally(function () {
          setTimeout(refreshStatus, 1000);
        });
    });
  }

  function restartServer() {
    showConfirm("Restart the Minecraft server? Players will be briefly disconnected.").then(function (ok) {
      if (!ok) return;
      var btn = document.getElementById("btn-restart");
      btn.disabled = true;
      api("POST", "/api/restart")
        .then(function (data) {
          if (data) showToast("Server restarting");
          setTimeout(refreshStatus, 3000);
        })
        .catch(function (err) {
          showToast(err.message, "error");
        })
        .finally(function () {
          setTimeout(refreshStatus, 1000);
        });
    });
  }

  // --------------- Logs ---------------

  function refreshLogs() {
    var lines = document.getElementById("log-lines").value;
    api("GET", "/api/logs?lines=" + lines)
      .then(function (data) {
        if (!data) return;
        var viewer = document.getElementById("log-viewer");
        viewer.textContent = data.logs || "No logs available.";
        viewer.scrollTop = viewer.scrollHeight;
      })
      .catch(function () {});
  }

  // --------------- Backup ---------------

  function triggerBackup() {
    var btn = document.getElementById("btn-backup");
    btn.disabled = true;
    api("POST", "/api/backup")
      .then(function (data) {
        if (!data) return;
        if (data.status === "started") {
          showToast("Backup started");
          showBackupProgress(true);
          startBackupPoll();
        }
      })
      .catch(function (err) {
        showToast(err.message, "error");
        btn.disabled = false;
      });
  }

  function showBackupProgress(visible) {
    var el = document.getElementById("backup-progress");
    if (visible) {
      el.classList.remove("hidden");
    } else {
      el.classList.add("hidden");
    }
  }

  function pollBackupStatus() {
    api("GET", "/api/backup/status")
      .then(function (data) {
        if (!data) return;
        var bar = document.getElementById("backup-progress-bar");
        var phase = document.getElementById("backup-phase");
        var pct = Math.min(100, Math.max(0, data.progress || 0));
        bar.style.width = pct + "%";
        phase.textContent = data.phase || "Working...";

        if (!data.running) {
          stopBackupPoll();
          showBackupProgress(false);
          document.getElementById("btn-backup").disabled = false;
          loadBackups();
          if (data.error) {
            showToast("Backup failed: " + data.error, "error");
          } else if (data.last_result) {
            showToast("Backup completed");
          }
        }
      })
      .catch(function () {});
  }

  function startBackupPoll() {
    stopBackupPoll();
    pollBackupStatus();
    state.backupPollInterval = setInterval(pollBackupStatus, 5000);
  }

  function stopBackupPoll() {
    if (state.backupPollInterval) {
      clearInterval(state.backupPollInterval);
      state.backupPollInterval = null;
    }
  }

  function loadBackups() {
    api("GET", "/api/backups")
      .then(function (data) {
        if (!data) return;
        var tbody = document.getElementById("backup-tbody");
        var backups = data.backups || [];
        if (backups.length === 0) {
          tbody.innerHTML = '<tr><td colspan="4" class="muted">No backups found.</td></tr>';
          return;
        }
        tbody.innerHTML = "";
        backups.forEach(function (b) {
          var tr = document.createElement("tr");

          var tdName = document.createElement("td");
          tdName.textContent = shortName(b.name);
          tdName.title = b.name;

          var tdSize = document.createElement("td");
          tdSize.textContent = formatBytes(b.size);

          var tdDate = document.createElement("td");
          tdDate.textContent = formatDate(b.time_created);

          var tdActions = document.createElement("td");
          tdActions.className = "backup-actions";

          var restoreBtn = document.createElement("button");
          restoreBtn.className = "btn btn-outline btn-sm";
          restoreBtn.textContent = "Restore";
          restoreBtn.addEventListener("click", function () {
            restoreBackup(b.name);
          });

          var deleteBtn = document.createElement("button");
          deleteBtn.className = "btn btn-danger btn-sm";
          deleteBtn.textContent = "Delete";
          deleteBtn.addEventListener("click", function () {
            deleteBackup(b.name);
          });

          tdActions.appendChild(restoreBtn);
          tdActions.appendChild(deleteBtn);
          tr.appendChild(tdName);
          tr.appendChild(tdSize);
          tr.appendChild(tdDate);
          tr.appendChild(tdActions);
          tbody.appendChild(tr);
        });
      })
      .catch(function () {});
  }

  function restoreBackup(objectName) {
    showConfirm(
      "Restore backup \"" + shortName(objectName) + "\"? The server will be stopped and the current world will be replaced."
    ).then(function (ok) {
      if (!ok) return;
      showToast("Restoring backup...");
      api("POST", "/api/restore", { object_name: objectName })
        .then(function (data) {
          if (data && data.success) {
            showToast("Backup restored successfully");
            refreshStatus();
          } else if (data) {
            showToast(data.detail || "Restore failed", "error");
          }
        })
        .catch(function (err) {
          showToast(err.message, "error");
        });
    });
  }

  function deleteBackup(objectName) {
    showConfirm(
      "Delete backup \"" + shortName(objectName) + "\"? This cannot be undone."
    ).then(function (ok) {
      if (!ok) return;
      api("DELETE", "/api/backups/" + encodeURIComponent(objectName))
        .then(function (data) {
          if (data && data.success) {
            showToast("Backup deleted");
            loadBackups();
          } else if (data) {
            showToast(data.detail || "Delete failed", "error");
          }
        })
        .catch(function (err) {
          showToast(err.message, "error");
        });
    });
  }

  // --------------- Polling ---------------

  function startPolling() {
    stopPolling();
    state.pollInterval = setInterval(refreshStatus, 10000);
  }

  function stopPolling() {
    if (state.pollInterval) {
      clearInterval(state.pollInterval);
      state.pollInterval = null;
    }
  }

  // --------------- Init ---------------

  document.addEventListener("DOMContentLoaded", function () {
    document.getElementById("login-form").addEventListener("submit", function (e) {
      e.preventDefault();
      login();
    });

    document.getElementById("btn-logout").addEventListener("click", logout);
    document.getElementById("btn-start").addEventListener("click", startServer);
    document.getElementById("btn-stop").addEventListener("click", stopServer);
    document.getElementById("btn-restart").addEventListener("click", restartServer);
    document.getElementById("btn-refresh-logs").addEventListener("click", refreshLogs);
    document.getElementById("btn-backup").addEventListener("click", triggerBackup);

    api("GET", "/api/status")
      .then(function (data) {
        if (data) {
          showDashboard();
        } else {
          showLogin();
        }
      })
      .catch(function () {
        showLogin();
      });
  });
})();
