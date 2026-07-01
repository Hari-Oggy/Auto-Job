/**
 * Universal Page Analyzer — The Agent's "Eyes"
 * 
 * Injected via Selenium's execute_script(). Returns a comprehensive
 * JSON snapshot of every interactive element on the current page.
 * Works across GreyHR, Workday, Greenhouse, Lever, PyjamaHR, etc.
 */
return (function () {
  "use strict";

  // ── Utility helpers ──────────────────────────────────────────────

  function isVisible(el) {
    try {
      if (!el) return false;
      if (el.offsetWidth === 0 && el.offsetHeight === 0) return false;
      var style = window.getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") return false;
      return true;
    } catch (e) { return false; }
  }

  function uniqueSelector(el) {
    try {
      if (el.name) return "[name='" + el.name + "']";
      if (el.id) return "#" + CSS.escape(el.id);
      // Build a path-based selector
      var path = [];
      var current = el;
      while (current && current !== document.body) {
        var tag = current.tagName.toLowerCase();
        var parent = current.parentElement;
        if (parent) {
          var siblings = Array.from(parent.children).filter(function(c) { return c.tagName === current.tagName; });
          if (siblings.length > 1) {
            var idx = siblings.indexOf(current) + 1;
            tag += ":nth-of-type(" + idx + ")";
          }
        }
        path.unshift(tag);
        current = parent;
      }
      return path.join(" > ");
    } catch (e) { return el.tagName || "unknown"; }
  }

  function getLabel(el) {
    try {
      // 1. <label for="id">
      if (el.id) {
        var lbl = document.querySelector("label[for='" + CSS.escape(el.id) + "']");
        if (lbl) return lbl.innerText.replace(/\s+/g, " ").trim();
      }
      // 2. Walk up to .field / .form-group / .form-field parent
      var parent = el.closest(".field, .form-group, .form-field, .form-row, .form-item");
      if (parent) {
        var parentLabel = parent.querySelector("label, .label, .field-label");
        if (parentLabel) return parentLabel.innerText.replace(/\s+/g, " ").trim();
      }
      // 3. data-vv-as (VeeValidate / GreyHR)
      if (el.getAttribute("data-vv-as")) return el.getAttribute("data-vv-as").trim();
      // 4. placeholder
      if (el.placeholder) return el.placeholder.trim();
      // 5. aria-label
      if (el.getAttribute("aria-label")) return el.getAttribute("aria-label").trim();
      // 6. title
      if (el.title) return el.title.trim();
      // 7. Nearest preceding sibling text
      var prev = el.previousElementSibling;
      if (prev && prev.tagName === "LABEL") return prev.innerText.replace(/\s+/g, " ").trim();
      if (prev && prev.tagName === "SPAN") return prev.innerText.replace(/\s+/g, " ").trim();
      return "";
    } catch (e) { return ""; }
  }

  function isRequired(el, label) {
    try {
      if (el.required) return true;
      if (el.getAttribute("aria-required") === "true") return true;
      if (label && label.includes("*")) return true;
      var parent = el.closest(".field, .form-group, .required");
      if (parent && parent.classList.contains("required")) return true;
      // Check if parent label has .required or .asterisk child
      if (el.id) {
        var lbl = document.querySelector("label[for='" + CSS.escape(el.id) + "']");
        if (lbl) {
          if (lbl.querySelector(".required, .asterisk")) return true;
          if (lbl.innerText.includes("*")) return true;
        }
      }
      return false;
    } catch (e) { return false; }
  }

  // ── Collect Forms & Fields ───────────────────────────────────────

  var forms = [];
  try {
    var formElements = document.querySelectorAll("form");
    if (formElements.length === 0) {
      // Some SPAs don't use <form>; treat the whole body as the form
      formElements = [document.body];
    }
    formElements.forEach(function (form, formIdx) {
      var fields = [];

      // --- Standard inputs ---
      form.querySelectorAll("input").forEach(function (inp) {
        var type = (inp.type || "text").toLowerCase();
        // Skip purely hidden inputs that aren't part of a custom dropdown
        if (type === "hidden") {
          var dropdownParent = inp.closest(".ui.dropdown, .dropdown, [role='listbox']");
          if (!dropdownParent) return; // skip
          // It's a dropdown hidden input
          var options = [];
          dropdownParent.querySelectorAll(".menu .item, [role='option']").forEach(function (item) {
            var val = item.getAttribute("data-value") || item.innerText.trim();
            if (val) options.push(val);
          });
          var label = getLabel(inp);
          if (!label) {
            // Try the dropdown's data-vv-as or text node
            label = inp.getAttribute("data-vv-as") || "";
          }
          fields.push({
            selector: uniqueSelector(inp),
            name: inp.name || "",
            type: "dropdown",
            label: label,
            required: isRequired(inp, label),
            value: inp.value || "",
            visible: isVisible(dropdownParent),
            options: options
          });
          return;
        }
        // Skip search inputs inside dropdowns (these are UI chrome, not data)
        if (type === "search" && inp.closest(".ui.dropdown, .dropdown")) return;

        var label = getLabel(inp);
        var field = {
          selector: uniqueSelector(inp),
          name: inp.name || "",
          type: type,
          label: label,
          required: isRequired(inp, label),
          value: inp.value || "",
          visible: isVisible(inp)
        };
        if (type === "checkbox" || type === "radio") {
          field.checked = inp.checked;
        }
        if (type === "file") {
          field.accept = inp.accept || "";
        }
        fields.push(field);
      });

      // --- Textareas ---
      form.querySelectorAll("textarea").forEach(function (ta) {
        var label = getLabel(ta);
        fields.push({
          selector: uniqueSelector(ta),
          name: ta.name || "",
          type: "textarea",
          label: label,
          required: isRequired(ta, label),
          value: ta.value || "",
          visible: isVisible(ta)
        });
      });

      // --- Native <select> ---
      form.querySelectorAll("select").forEach(function (sel) {
        var label = getLabel(sel);
        var options = [];
        sel.querySelectorAll("option").forEach(function (opt) {
          if (opt.value) options.push(opt.textContent.trim());
        });
        fields.push({
          selector: uniqueSelector(sel),
          name: sel.name || "",
          type: "dropdown",
          label: label,
          required: isRequired(sel, label),
          value: sel.value || "",
          visible: isVisible(sel),
          options: options
        });
      });

      // Only include forms that have at least one field
      if (fields.length > 0) {
        forms.push({
          id: "form_" + formIdx,
          fields: fields
        });
      }
    });
  } catch (e) {
    forms.push({ id: "form_error", error: String(e), fields: [] });
  }

  // ── Collect Buttons ──────────────────────────────────────────────

  var buttons = [];
  try {
    // <button> elements
    document.querySelectorAll("button").forEach(function (btn) {
      var text = btn.innerText.replace(/\s+/g, " ").trim();
      if (!text) return;
      buttons.push({
        text: text,
        selector: uniqueSelector(btn),
        visible: isVisible(btn),
        enabled: !btn.disabled,
        type: btn.type || "button"
      });
    });

    // <input type="submit">
    document.querySelectorAll("input[type='submit']").forEach(function (btn) {
      buttons.push({
        text: btn.value || "Submit",
        selector: uniqueSelector(btn),
        visible: isVisible(btn),
        enabled: !btn.disabled,
        type: "submit"
      });
    });

    // Action links (Apply, Submit, Next, Continue, Save)
    var actionKeywords = /^(apply|submit|next|continue|save|send|confirm|sign|login|register)/i;
    document.querySelectorAll("a").forEach(function (link) {
      var text = link.innerText.replace(/\s+/g, " ").trim();
      if (text && actionKeywords.test(text) && isVisible(link)) {
        buttons.push({
          text: text,
          selector: uniqueSelector(link),
          visible: true,
          enabled: true,
          type: "link"
        });
      }
    });
  } catch (e) {
    buttons.push({ text: "Error collecting buttons: " + e, selector: "", visible: false, enabled: false, type: "error" });
  }

  // ── Collect Errors / Validation Messages ─────────────────────────

  var errors = [];
  try {
    var errorSelectors = [
      ".error-message", ".validation-error", ".field-error",
      ".invalid-feedback", ".help-block.error", ".text-danger",
      "[role='alert']", ".alert-danger", ".alert-error"
    ];
    document.querySelectorAll(errorSelectors.join(", ")).forEach(function (el) {
      var text = el.innerText.replace(/\s+/g, " ").trim();
      if (text && isVisible(el)) {
        errors.push({
          text: text,
          selector: uniqueSelector(el)
        });
      }
    });

    // Also check for inputs with .error or .invalid class
    document.querySelectorAll("input.error, input.invalid, .field.error, .form-group.has-error").forEach(function (el) {
      var label = getLabel(el);
      if (label && isVisible(el)) {
        errors.push({
          text: "Field error on: " + label,
          selector: uniqueSelector(el)
        });
      }
    });
  } catch (e) { /* ignore */ }

  // ── Collect Dialogs / Modals ─────────────────────────────────────

  var dialogs = [];
  try {
    document.querySelectorAll("[role='dialog'], .modal.show, .modal.active, .modal.visible, .dialog").forEach(function (el) {
      if (!isVisible(el)) return;
      var text = el.innerText.replace(/\s+/g, " ").trim().substring(0, 500);
      var dialogButtons = [];
      el.querySelectorAll("button").forEach(function (btn) {
        var btnText = btn.innerText.trim();
        if (btnText) dialogButtons.push(btnText);
      });
      dialogs.push({
        text: text,
        selector: uniqueSelector(el),
        buttons: dialogButtons
      });
    });
  } catch (e) { /* ignore */ }

  // ── Progress / Wizard Step Detection ─────────────────────────────

  var progress = { currentStep: null, totalSteps: null, stepLabels: [] };
  try {
    // Look for step indicators
    var stepContainers = document.querySelectorAll(".steps, .wizard, .stepper, [role='tablist'], .progress-steps");
    stepContainers.forEach(function (container) {
      var steps = container.querySelectorAll(".step, .wizard-step, [role='tab'], li");
      if (steps.length > 0) {
        progress.totalSteps = steps.length;
        progress.stepLabels = [];
        steps.forEach(function (s, i) {
          progress.stepLabels.push(s.innerText.replace(/\s+/g, " ").trim());
          if (s.classList.contains("active") || s.classList.contains("current") || s.getAttribute("aria-selected") === "true") {
            progress.currentStep = i + 1;
          }
        });
      }
    });

    // Progress bar percentage
    var progressBar = document.querySelector(".progress-bar, progress, [role='progressbar']");
    if (progressBar) {
      var pct = progressBar.getAttribute("aria-valuenow") || progressBar.value || progressBar.style.width;
      if (pct) progress.percentComplete = String(pct);
    }
  } catch (e) { /* ignore */ }

  // ── Page Type Heuristic ──────────────────────────────────────────

  var pageType = "unknown";
  try {
    var bodyText = (document.body.innerText || "").toLowerCase();
    var hasForm = forms.length > 0 && forms[0].fields && forms[0].fields.length > 0;
    var hasPasswordInput = !!document.querySelector("input[type='password']");
    var hasApplyButton = buttons.some(function (b) { return /apply/i.test(b.text); });
    var hasSubmitButton = buttons.some(function (b) { return /submit/i.test(b.text) || b.type === "submit"; });
    var hasFileInput = forms.some(function (f) { return f.fields && f.fields.some(function (fld) { return fld.type === "file"; }); });
    var hasTextInputs = forms.some(function (f) { return f.fields && f.fields.some(function (fld) { return ["text", "email", "tel", "number", "url"].indexOf(fld.type) >= 0; }); });
    var hasChoiceInputs = forms.some(function (f) { return f.fields && f.fields.some(function (fld) { return ["checkbox", "radio", "dropdown"].indexOf(fld.type) >= 0; }); });
    var successKeywords = /(thank\s*you|successfully\s*submitted|application\s*received|application\s*complete)/;

    if (hasPasswordInput) {
      pageType = "login_page";
    } else if (successKeywords.test(bodyText)) {
      pageType = "success_page";
    } else if (errors.length > 0) {
      pageType = "error_page";
    } else if (hasForm && hasTextInputs) {
      // Check if it's mostly screening questions
      if (hasChoiceInputs && !hasTextInputs) {
        pageType = "screening_questions";
      } else {
        pageType = "application_form";
      }
    } else if (hasForm && hasChoiceInputs && !hasTextInputs) {
      pageType = "screening_questions";
    } else if (hasApplyButton && !hasForm) {
      pageType = "job_description";
    } else if (hasSubmitButton && hasForm) {
      // Check if fields are mostly disabled/readonly → review page
      var totalFields = 0;
      var disabledFields = 0;
      forms.forEach(function (f) {
        f.fields.forEach(function (fld) {
          totalFields++;
          // We can't easily check disabled from our data, so just classify as form
        });
      });
      pageType = "application_form";
    } else if (hasApplyButton) {
      pageType = "job_description";
    }
  } catch (e) { /* keep "unknown" */ }

  // ── Assemble final snapshot ──────────────────────────────────────

  return {
    url: window.location.href,
    title: document.title,
    pageType: pageType,
    forms: forms,
    buttons: buttons,
    errors: errors,
    dialogs: dialogs,
    progress: progress
  };
})();
