<?php
/**
 * Read-only administration and Entry List guidance for existing naming rules.
 *
 * Never changes saved rules, Entry data, download selection or NEW coverage.
 */
namespace GFBulkRename;

if (!defined('ABSPATH')) { exit; }

final class Admin_Experience {
    public static function settings_url(int $form_id = 0): string {
        return admin_url('options-general.php?page=gf-bulk-rename-settings' .
            ($form_id > 0 ? '&gfbrc_form=' . $form_id : ''));
    }

    public static function plugin_links(array $links): array {
        if (current_user_can('manage_options')) {
            array_unshift($links, '<a href="' . esc_url(self::settings_url()) . '">' .
                esc_html__('Settings', 'gf-bulk-rename-counter') . '</a>');
        }
        return $links;
    }

    /** Native GF toolbar on form editor, settings and Entries screens. */
    public static function gf_toolbar(array $items, $form_id): array {
        if (!current_user_can('manage_options')) { return $items; }
        $id = is_scalar($form_id) ? absint($form_id) : 0;
        $items['gfbrc_settings'] = [
            'label' => __('File naming settings', 'gf-bulk-rename-counter'),
            'title' => __('Configure GF Bulk Rename for this form', 'gf-bulk-rename-counter'),
            'url' => self::settings_url($id),
            'capabilities' => ['manage_options'],
            'priority' => 500,
        ];
        return $items;
    }

    /**
     * Explains exactly the configured naming choice. A configured method is
     * not a promise that every Entry has a usable value or an eligible upload.
     */
    public static function status(array $form): array {
        $id = (int)($form['id'] ?? 0);
        $saved = get_option(Form_Naming_Rules::OPTION_NAME, []);
        if (!is_array($saved)) {
            return ['warning',
                __('Per-form rules need attention', 'gf-bulk-rename-counter'),
                __('Saved per-form rules cannot be read. Ask an administrator to inspect the configuration before downloading.', 'gf-bulk-rename-counter')];
        }
        if (array_key_exists((string)$id, $saved)) {
            try {
                $rule = Form_Naming_Rules::for_form($form);
            } catch (\Throwable $e) {
                return ['warning',
                    __('Per-form rule needs repair', 'gf-bulk-rename-counter'),
                    __('The saved naming fields or order are no longer valid. Reopen and save this form rule before using independent ZIP downloads.', 'gf-bulk-rename-counter')];
            }
            if ($rule && $rule['method'] === 'single') {
                $labels = Form_Naming_Rules::eligible_fields($form);
                return ['ready',
                    __('Independent ZIP: Single Field', 'gf-bulk-rename-counter'),
                    sprintf(__('Filenames use %1$s (field %2$d). An empty or unsafe Entry value stops ZIP preparation; it does not silently fall back to the original name.', 'gf-bulk-rename-counter'),
                        $labels[$rule['field_id']], $rule['field_id']), '1234.jpg'];
            }
            if ($rule && $rule['method'] === 'composite') {
                $labels = Form_Naming_Rules::eligible_fields($form);
                $parts = [];
                foreach ($rule['field_ids'] as $field_id) {
                    $parts[] = sprintf(__('%1$s (field %2$d)', 'gf-bulk-rename-counter'),
                        $labels[$field_id], $field_id);
                }
                return ['ready',
                    __('Independent ZIP: Composite', 'gf-bulk-rename-counter'),
                    sprintf(__('Filenames combine these fields in order: %1$s. Separator: %2$s. Missing or unsafe values stop ZIP preparation.', 'gf-bulk-rename-counter'),
                        implode(' → ', $parts), $rule['separator'] === '' ?
                            __('(none)', 'gf-bulk-rename-counter') : $rule['separator']),
                        implode($rule['separator'], array_map(static fn($i) => 'Value' . $i, range(1, count($rule['field_ids'])))) . '.jpg'];
            }
        }
        $global = get_option(Settings_Page::OPTION_NAME, []);
        if (!is_array($global)) { $global = []; }
        $counter = (int)($global['counter_field_id'] ?? 0);
        $scope = (int)($global['form_id'] ?? 0);
        $name = array_key_exists((string)$id, $saved)
            ? __('Independent ZIP: explicit Legacy rule', 'gf-bulk-rename-counter')
            : __('Independent ZIP: inherited Legacy defaults', 'gf-bulk-rename-counter');
        if ($counter <= 0) {
            return ['unchanged', $name,
                __('No Counter Field ID is configured. Original filenames are intentional for Legacy and inherited independent ZIP downloads.', 'gf-bulk-rename-counter')];
        }
        if ($scope > 0 && $scope !== $id) {
            return ['unchanged', $name,
                sprintf(__('Legacy targets form %d, not this form. Original filenames here are expected.', 'gf-bulk-rename-counter'), $scope)];
        }
        $field = \GFAPI::get_field($form, $counter);
        if (!is_object($field)) {
            return ['warning', $name,
                sprintf(__('Counter Field ID %d does not exist on this form. Legacy cannot rename these files; correct the global setting.', 'gf-bulk-rename-counter'), $counter)];
        }
        return ['ready', $name,
            sprintf(__('Legacy uses %1$s (field %2$d) and generates d[COUNTER].extension. Entries with an empty or zero counter retain their original filename.', 'gf-bulk-rename-counter'),
                (string)($field->label ?? __('Untitled field', 'gf-bulk-rename-counter')), $counter), 'd1234.jpg'];
    }

    public static function render_status(array $form): void {
        $status = self::status($form);
        [$state, $title, $detail] = $status;
        // Ordinary configuration state is a summary, not a WordPress warning.
        $classes = $state === 'warning' ? 'notice notice-warning inline ' : '';
        echo '<div class="' . $classes . 'gfbrc-rule-status gfbrc-status-' .
            esc_attr($state) . '" data-gfbrc-status="' . esc_attr($state) .
            '"><p class="gfbrc-status-heading"><strong>' . esc_html($title) .
            '</strong></p><p class="gfbrc-status-detail">' . esc_html($detail) . '</p>';
        if (isset($status[3])) {
            echo '<p>' . esc_html(__('Illustrative filename only:', 'gf-bulk-rename-counter')) .
                ' <code><bdi dir="ltr">' . esc_html($status[3]) . '</bdi></code></p>';
        }
        if ($state === 'unchanged') {
            echo '<p>' . esc_html__('Unchanged filenames here reflect the current configuration, not proof of a download failure. Individual missing Entry values can also leave Legacy names unchanged.', 'gf-bulk-rename-counter') . '</p>';
        }
        if ($state === 'warning') {
            echo '<p>' . esc_html__('Configuration needs attention before renamed downloads can be expected.', 'gf-bulk-rename-counter') . '</p>';
        }
        if (current_user_can('manage_options')) {
            echo '<p><a href="' . esc_url(self::settings_url((int)$form['id'])) . '">' .
                esc_html__('Review naming settings for this form', 'gf-bulk-rename-counter') . '</a></p>';
        } elseif ($state !== 'ready') {
            echo '<p>' . esc_html__('Ask an administrator to review the naming settings.', 'gf-bulk-rename-counter') . '</p>';
        }
        echo '</div>';
    }

    public static function settings_intro(): void {
        echo '<p><strong>' . esc_html__('1. Which Entries should be downloaded?', 'gf-bulk-rename-counter') . '</strong> ' .
            esc_html__('Choose the download scope on the Gravity Forms Entries page.', 'gf-bulk-rename-counter') . '</p>';
        echo '<p><strong>' . esc_html__('2. What names should the downloaded files have?', 'gf-bulk-rename-counter') . '</strong> ' .
            esc_html__('Choose a naming rule below. Your original uploaded files are never renamed.', 'gf-bulk-rename-counter') . '</p>';
    }

    /** Entry List only; never mount download workflows on native Entry Detail. */
    public static function is_entry_list(): bool {
        return ($_GET['page'] ?? '') === 'gf_entries' && in_array($_GET['view'] ?? '', ['', 'entries'], true);
    }

    /** Compact, read-only orientation adjacent to the native GF Entry actions. */
    public static function entries_footer(): void {
        if (!self::is_entry_list() ||
            !class_exists('GFAPI') ||
            !\GFCommon::current_user_can_any('gravityforms_view_entries')) { return; }
        $id = isset($_GET['id']) && is_scalar($_GET['id']) ? absint($_GET['id']) : 0;
        if (!$id) { return; }
        $form = \GFAPI::get_form($id);
        if (!is_array($form)) { return; }
        echo '<section id="gfbrc-entries-guide" aria-labelledby="gfbrc-guide-title">';
        echo '<h2 id="gfbrc-guide-title">' .
            esc_html__('File downloads and naming', 'gf-bulk-rename-counter') . '</h2>';
        echo '<p class="gfbrc-form-context"><strong>' . esc_html(sprintf(__('Form: %1$s (ID %2$d)', 'gf-bulk-rename-counter'), (string)($form['title'] ?? ''), $id)) . '</strong></p>';
        echo '<p class="gfbrc-lead">' . esc_html__('First select which Entries to download. Naming is configured separately and changes only filenames inside the ZIP.', 'gf-bulk-rename-counter') . '</p>';
        echo '<fieldset id="gfbrc-intents"><legend>' . esc_html__('Which download should I use?', 'gf-bulk-rename-counter') . '</legend>';
        foreach ([
            'selected' => [__('Files from specific checked Entries', 'gf-bulk-rename-counter'), 'Selected'],
            'filtered' => [__('Files matching the current search or filter', 'gf-bulk-rename-counter'), 'All matching'],
            'recent' => [__('Files from the most recent Entries', 'gf-bulk-rename-counter'), 'Recent N'],
            'new' => [__('New Entries with explicit receipt confirmation', 'gf-bulk-rename-counter'), 'NEW'],
            'all' => [__('All eligible files in this form', 'gf-bulk-rename-counter'), 'ALL'],
        ] as $mode => [$label, $identifier]) {
            echo '<button type="button" class="button gfbrc-intent" data-gfbrc-intent="' . esc_attr($mode) .
                '" aria-pressed="false" aria-controls="gfbrc-' . esc_attr($mode) . '-panel" disabled>' .
                esc_html($label) . ' <bdi dir="ltr">(' . esc_html($identifier) . ')</bdi></button>';
        }
        echo '</fieldset><p id="gfbrc-mode-unavailable" class="description" hidden>' .
            esc_html(__('Some choices are unavailable on this page. Use the native Entry List when row selection is available.', 'gf-bulk-rename-counter')) . '</p>';
        echo '<div id="gfbrc-other-results" role="status" aria-live="polite"></div>';
        echo '<h3 class="gfbrc-current-heading">' . esc_html__('How filenames will be generated for this form', 'gf-bulk-rename-counter') . '</h3>';
        self::render_status($form);
        echo '<p class="description">' . esc_html__('Legacy may keep original names for missing or zero counters. Invalid Single Field or Composite values stop independent ZIP preparation.', 'gf-bulk-rename-counter') . '</p>';
        echo '<details><summary>' . esc_html(__('Original Bulk Download and naming', 'gf-bulk-rename-counter')) . '</summary><p>' .
            esc_html(__('The original Bulk Download action uses global Legacy settings only. All five independent ZIP choices use this form’s effective rule. Illustrations are examples, not real Entry previews; missing counters and collisions can change the final names.', 'gf-bulk-rename-counter')) . '</p></details>';
        echo '</section>';
        foreach ([
            'selected' => __('Selected: tick rows on this page; choose Download Flat ZIP with Rename from Bulk Actions, then Apply.', 'gf-bulk-rename-counter'),
            'filtered' => __('All matching: select all matching Entries with the checkbox near Bulk Actions; current filters apply across pages, up to 500 Entries.', 'gf-bulk-rename-counter'),
        ] as $mode => $instruction) {
            echo '<section id="gfbrc-' . esc_attr($mode) . '-panel" hidden><h2 tabindex="-1">' .
                esc_html($mode === 'selected' ? 'Selected' : 'All matching') . '</h2><p>' . esc_html($instruction) . '</p>';
            if ($mode === 'selected') {
                echo '<p>' . esc_html(__('Clear the all-matching selection before applying Selected. This choice does not change your checked rows or the native Bulk Actions menu.', 'gf-bulk-rename-counter')) . '</p>';
            } else {
                echo '<p>' . esc_html(__('Use the independent Flat ZIP action and Apply. Checked rows do not limit All matching; narrow the current filters if more than 500 Entries match.', 'gf-bulk-rename-counter')) . '</p><p id="gfbrc-filter-scope" role="status"></p>';
            }
            echo '<p class="description">' . esc_html(__('This download does not change NEW history.', 'gf-bulk-rename-counter')) . '</p></section>';
        }
        ?>
<style id="gfbrc-guide-style">
/* GFBRC-only workspace; never restyle native GF tablenav or other wp-admin forms. */
#gfbrc-entries-workspace{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;align-items:start;width:100%;max-width:980px;margin:16px 0}
#gfbrc-intents{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:8px;margin:12px 0;padding:0;border:0}
#gfbrc-intents legend{font-weight:600;margin:0 0 8px;padding:0}
#gfbrc-intents .button{white-space:normal;height:auto;min-height:44px;text-align:start;padding:8px 12px;line-height:1.55}
#gfbrc-intents .button[aria-pressed=true]{border:2px solid #2271b1;background:#f0f6fc;font-weight:600}
#gfbrc-other-results:not(:empty){border-inline-start:3px solid #dba617;padding:8px 12px;background:#fff8e5;margin:12px 0;overflow-wrap:anywhere}
#gfbrc-other-results p{margin:4px 0}
#gfbrc-new-diagnostic[data-risk=true]{background:#fff8e5;border-inline-start:3px solid #dba617;padding:10px 12px}
#gfbrc-new-diagnostic ul,#gfbrc-zero-review ul{padding-inline-start:1.5em;list-style:disc}
#gfbrc-zero-review summary{cursor:pointer;min-height:24px}
#gfbrc-entries-workspace a:focus-visible,#gfbrc-entries-workspace summary:focus-visible{outline:2px solid #2271b1;outline-offset:2px}
#gfbrc-entries-workspace>section{box-sizing:border-box;min-width:0;margin:0;padding:18px 20px;border:1px solid #c3c4c7;background:#fff;overflow-wrap:anywhere}
#gfbrc-entries-workspace>#gfbrc-recent-panel{grid-column:1/-1}
#gfbrc-entries-guide{box-sizing:border-box;grid-column:1/-1;max-width:980px;margin:12px 0;padding:18px 20px;border:1px solid #c3c4c7;background:#fff;overflow-wrap:anywhere}
#gfbrc-entries-workspace #gfbrc-entries-guide{margin:0}
#gfbrc-entries-guide h2,#gfbrc-entries-workspace .gfbrc-panel-header h2{font-size:16px;font-weight:600;line-height:1.45;margin:0}
#gfbrc-entries-guide h2{margin-bottom:8px}
#gfbrc-entries-guide .gfbrc-current-heading{font-size:14px;font-weight:600;margin:16px 0 8px}
#gfbrc-entries-guide .gfbrc-rule-status{background:#f6f7f7;border:1px solid #dcdcde;border-inline-start:3px solid #8c8f94;margin:8px 0;padding:10px 14px;max-width:72ch}
#gfbrc-entries-guide .gfbrc-rule-status.gfbrc-status-warning{border-inline-start-color:#dba617;background:#fff9e5}
#gfbrc-entries-guide .gfbrc-rule-status p{line-height:1.65;margin:4px 0}
#gfbrc-entries-guide .gfbrc-status-heading{font-size:13px}
#gfbrc-entries-guide .gfbrc-status-detail{color:#50575e}
#gfbrc-entries-guide .gfbrc-lead,#gfbrc-entries-guide .description{max-width:72ch}
#gfbrc-entries-guide .gfbrc-lead{margin:0 0 14px;line-height:1.75}
#gfbrc-entries-guide summary{cursor:pointer;padding:8px 0}
#gfbrc-entries-guide ul{list-style:disc;padding-inline-start:1.6em;margin:8px 0}
#gfbrc-entries-guide li{margin-bottom:8px;line-height:1.7}
#gfbrc-entries-guide .notice{margin:12px 0;padding:8px 12px}
#gfbrc-entries-guide .notice p{margin:4px 0;line-height:1.75}
#gfbrc-entries-workspace .gfbrc-panel-header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin:0 0 12px}
#gfbrc-entries-workspace .gfbrc-panel-header .button{flex-shrink:0;margin:0;min-height:32px;white-space:normal;line-height:1.4}
#gfbrc-entries-workspace .description{color:#50575e;line-height:1.75;margin:10px 0}
#gfbrc-entries-workspace .gfbrc-panel-intro{font-weight:500;line-height:1.6;margin:0 0 10px;max-width:68ch}
#gfbrc-entries-workspace #gfbrc-all-guide{max-width:68ch}
#gfbrc-entries-workspace .gfbrc-panel-result{margin:12px 0 0;line-height:1.7;min-height:0}
#gfbrc-entries-workspace .gfbrc-panel-result:empty{display:none}
#gfbrc-entries-workspace .gfbrc-panel-actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:14px 0 0}
#gfbrc-entries-workspace .gfbrc-panel-actions:has(>[hidden]:only-child){display:none}
#gfbrc-entries-workspace #gfbrc-new-review-wrap{display:inline-flex;align-items:flex-start;gap:8px;line-height:1.7}
#gfbrc-entries-workspace #gfbrc-new-review-wrap input{margin:4px 0 0;flex-shrink:0}
#gfbrc-entries-workspace #gfbrc-new-guide{border-inline-start:3px solid #dba617;padding:10px 12px;background:#fff8e5;color:#3c434a}
#gfbrc-entries-workspace .button:focus-visible,#gfbrc-entries-guide summary:focus-visible{outline:2px solid #2271b1;outline-offset:2px}
#gfbrc-entries-workspace [hidden]{display:none!important}
#gfbrc-entries-guide bdi,#gfbrc-entries-workspace bdi{unicode-bidi:isolate}
@media(max-width:782px){#gfbrc-entries-workspace{grid-template-columns:minmax(0,1fr);gap:12px;max-width:100%}#gfbrc-entries-workspace>section,#gfbrc-entries-guide{padding:14px 12px;max-width:100%}}
</style>
<script id="gfbrc-guide-position">
(function () {
  var guide = document.getElementById('gfbrc-entries-guide');
  if (!guide) return;
  var apply = document.getElementById('doaction');
  var workspace = document.createElement('div');
  workspace.id = 'gfbrc-entries-workspace';
  if (apply) (apply.closest('.tablenav') || apply).insertAdjacentElement('afterend', workspace);
  else guide.insertAdjacentElement('beforebegin', workspace);
  workspace.appendChild(guide);
  ['selected','filtered'].forEach(function(mode) {workspace.appendChild(document.getElementById('gfbrc-'+mode+'-panel'));});
  function initialise() {
    var buttons = Array.from(guide.querySelectorAll('[data-gfbrc-intent]'));
    var active = '';
    var modeNames = {selected:'Selected',filtered:'All matching',recent:'Recent N',new:'NEW',all:'ALL'};
    var resultBox = document.getElementById('gfbrc-other-results');
    var flatScript = document.getElementById('gfbrc-independent-flat-zip');
    var cfg = flatScript ? JSON.parse(flatScript.dataset.config) : null;
    var nativeAction = cfg && document.querySelector('select[name="action"] option[value="'+cfg.action+'"], select[name="action2"] option[value="'+cfg.action+'"]');
    var nativeApply = document.getElementById('doaction') || document.getElementById('doaction2');
    var filteredText = document.getElementById('gfbrc-filter-scope');
    if (cfg) {
      filteredText.textContent = !cfg.scopeSeal || !cfg.effectiveSeal || !cfg.effectiveCapture || !Number.isSafeInteger(cfg.matchingCount)
        ? cfg.scopeUnavailable : cfg.matchingCount===0 ? cfg.noMatches : cfg.matchingCount>500 ? cfg.overLimit :
          cfg.confirmGlobal.replace('%d', String(cfg.matchingCount));
    }
    function syncResults() {
      resultBox.replaceChildren();
      ['new','all','recent'].forEach(function(mode) {
        if (mode === active) return;
        var result = document.getElementById('gfbrc-'+mode+'-result');
        if (!result || !result.textContent.trim()) return;
        var line = document.createElement('p');
        var label = document.createElement('bdi'); label.dir='ltr'; label.textContent=modeNames[mode]+': ';
        line.append(label, document.createTextNode(result.textContent));
        if (mode === 'new') {
          var diagnostic = document.getElementById('gfbrc-new-diagnostic-meaning');
          if (diagnostic && diagnostic.textContent) line.append(document.createTextNode(' '+diagnostic.textContent));
        }
        resultBox.appendChild(line);
      });
    }
    buttons.forEach(function(button) {
      var mode = button.dataset.gfbrcIntent;
      var panel = document.getElementById('gfbrc-'+mode+'-panel');
      var nativeMode = mode === 'selected' || mode === 'filtered';
      button.disabled = !panel || (nativeMode && (!nativeAction || !nativeApply ||
        (mode === 'selected' && !document.querySelector('input[type="checkbox"][name="entry[]"],input[type="checkbox"][name="lead[]"],input[type="checkbox"][name="entry_ids[]"]')) ||
        (mode === 'filtered' && !document.getElementById('gfbrc-all-matching') && !document.getElementById('all_entries'))));
      if (panel) panel.hidden = true;
      button.addEventListener('click', function() {
        if (button.disabled) return;
        active = mode;
        buttons.forEach(function(other) {
          var target = document.getElementById('gfbrc-'+other.dataset.gfbrcIntent+'-panel');
          other.setAttribute('aria-pressed',String(other===button));
          if (target) target.hidden = other!==button;
        });
        syncResults();
        var heading = panel.querySelector('h2');
        if (heading) {heading.tabIndex=-1;heading.focus();}
      });
    });
    document.getElementById('gfbrc-mode-unavailable').hidden = !buttons.some(function(b){return b.disabled;});
    ['new','all','recent'].forEach(function(mode) {
      var result = document.getElementById('gfbrc-'+mode+'-result');
      if (result) new MutationObserver(syncResults).observe(result,{childList:true,subtree:true,characterData:true});
    });
    var diag = document.getElementById('gfbrc-new-diagnostic');
    if (diag) new MutationObserver(syncResults).observe(diag,{childList:true,subtree:true,characterData:true});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialise, {once:true});
  else initialise();
  // Back/forward cache may restore a prepared operation after native navigation.
  window.addEventListener('pageshow', function(event){if(event.persisted) window.location.reload();});
})();
</script>
        <?php
    }
}
