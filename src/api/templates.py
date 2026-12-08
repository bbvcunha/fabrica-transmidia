"""Template HTML5 leve e acessível (`M-05`) para revisão HITL `#03` em `127.0.0.1`."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def render_episode_hitl_html(episode_summary: dict[str, Any]) -> str:
    """Renderiza página `M-05` com `<video>`, tabela `D-53B`, Shadow Critic, FinOps e `G-02`."""
    ep_id = str(episode_summary.get("episode_id", ""))
    prog_id = str(episode_summary.get("program_id", ""))
    status = str(episode_summary.get("status", "UNKNOWN"))
    stage = str(episode_summary.get("current_stage", "M1"))
    provider = str(episode_summary.get("media_provider", "flow_dropzone"))

    finops = episode_summary.get("finops") or {}
    spent_usd = float(finops.get("spent_usd", 0.0))
    spent_brl = float(finops.get("spent_brl", 0.0))
    cap_usd = float(finops.get("budget_cap_usd", 2.50))
    cpi = float(finops.get("cpi", 1.0))
    pct = min(100.0, round((spent_usd / cap_usd) * 100.0, 1)) if cap_usd > 0 else 0.0

    pending_list = episode_summary.get("pending_hitl") or []
    active_gate_id = "T-31/Master_Release"
    pending_summary = "Nenhum portão bloqueado no momento."
    if pending_list and isinstance(pending_list[0], dict):
        active_gate_id = str(pending_list[0].get("gate_id") or active_gate_id)
        pending_summary = str(pending_list[0].get("summary") or pending_summary)

    shadow_records = episode_summary.get("shadow_critic_records") or []
    if pending_list and isinstance(pending_list[0], dict) and pending_list[0].get("shadow_verdict"):
        shadow_decision = str(pending_list[0].get("shadow_verdict") or "N/A")
        shadow_rationale = str(pending_list[0].get("shadow_rationale") or pending_summary)
        shadow_gate = active_gate_id
    elif shadow_records and isinstance(shadow_records[-1], dict):
        last_shadow = shadow_records[-1]
        shadow_decision = str(last_shadow.get("shadow_decision") or "N/A")
        shadow_rationale = str(last_shadow.get("rationale") or "")
        shadow_gate = str(last_shadow.get("gate_id") or active_gate_id)
    else:
        shadow_decision = "AGUARDANDO"
        shadow_rationale = "Sem deliberação registrada do Shadow Critic ainda."
        shadow_gate = active_gate_id

    video_filename = str(episode_summary.get("preview_media_filename") or "")
    if not video_filename:
        master_uri = episode_summary.get("master_video_uri")
        if isinstance(master_uri, str) and master_uri:
            video_filename = Path(master_uri).name
    video_src = (
        f"/episodes/{_esc(ep_id)}/media/{_esc(video_filename)}"
        if video_filename
        else f"/episodes/{_esc(ep_id)}/media/preview.mp4"
    )

    bp = episode_summary.get("retention_blueprint") or {}
    beats = bp.get("beats") if isinstance(bp, dict) else []
    beat_rows_html: list[str] = []
    if isinstance(beats, list) and beats:
        for beat in beats:
            if not isinstance(beat, dict):
                continue
            bid = _esc(beat.get("beat_id", ""))
            t0 = float(beat.get("t_start_sec", 0.0))
            t1 = float(beat.get("t_end_sec", 0.0))
            comp = _esc(beat.get("component", ""))
            pacing = _esc(beat.get("pacing_mode", ""))
            spoken = _esc(beat.get("spoken_line") or beat.get("narration_line") or "")
            visual = _esc(beat.get("visual_action") or beat.get("visual_anchor") or "")
            beat_rows_html.append(
                f"<tr>"
                f"<th scope='row' data-time='{t0:.2f}'>{bid}</th>"
                f"<td>{t0:.1f}s – {t1:.1f}s</td>"
                f"<td><span class='badge'>{comp}</span></td>"
                f"<td>{pacing}</td>"
                f"<td>{spoken}</td>"
                f"<td>{visual}</td>"
                f"</tr>"
            )
    else:
        beat_rows_html.append(
            "<tr><th scope='row'>—</th><td colspan='5'>"
            "Retention Blueprint (D-53B) ainda não gerado."
            "</td></tr>"
        )

    gov = episode_summary.get("governance") or {}
    g02_entries = gov.get("G-02") if isinstance(gov, dict) else []
    g02_items_html: list[str] = []
    if isinstance(g02_entries, list):
        for rev in g02_entries:
            if not isinstance(rev, dict):
                continue
            rev_items = rev.get("items") or []
            if isinstance(rev_items, list):
                for item in rev_items:
                    if not isinstance(item, dict):
                        continue
                    shot_ref = _esc(item.get("shot_or_asset_id", ""))
                    tc_ref = _esc(item.get("timecode_or_frame", ""))
                    sev_ref = _esc(item.get("severity", ""))
                    note_txt = _esc(item.get("note", ""))
                    g02_items_html.append(
                        f"<li><strong>[{sev_ref}] {shot_ref} @ {tc_ref}:</strong> {note_txt}</li>"
                    )
    g02_section_html = (
        f"<ul>{''.join(g02_items_html)}</ul>"
        if g02_items_html
        else "<p>Nenhuma nota G-02 registrada ainda.</p>"
    )

    action_url = f"/episodes/{_esc(ep_id)}/gates/{_esc(active_gate_id)}/decision"

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>M-05 Dailies &amp; HITL #03 — {_esc(ep_id)}</title>
  <style>
    :root {{
      --bg: #0f172a;
      --surface: #1e293b;
      --surface-alt: #273549;
      --border: #475569;
      --text: #f8fafc;
      --muted: #cbd5e1;
      --accent: #38bdf8;
      --approve: #16a34a;
      --revise: #d97706;
      --abort: #dc2626;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 1.5rem;
      font-family: system-ui, -apple-system, sans-serif;
      line-height: 1.5;
      background: var(--bg);
      color: var(--text);
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 1rem;
      margin-block-end: 1.5rem;
      padding-block-end: 1rem;
      border-block-end: 1px solid var(--border);
    }}
    h1, h2, h3 {{ margin-block: 0 0.75rem; }}
    .grid {{
      display: grid;
      grid-template-columns: minmax(280px, 360px) 1fr;
      gap: 1.5rem;
      align-items: start;
    }}
    @media (width < 860px) {{
      .grid {{ grid-template-columns: 1fr; }}
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 0.75rem;
      padding: 1.25rem;
      margin-block-end: 1.25rem;
    }}
    video {{
      inline-size: 100%;
      aspect-ratio: 9 / 16;
      max-block-size: 540px;
      background: #000;
      border-radius: 0.5rem;
    }}
    .badge {{
      display: inline-block;
      padding: 0.2rem 0.55rem;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 600;
      background: var(--surface-alt);
      border: 1px solid var(--border);
    }}
    .metrics {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
      gap: 0.75rem;
    }}
    .metric-box {{
      background: var(--surface-alt);
      padding: 0.75rem;
      border-radius: 0.5rem;
    }}
    .metric-label {{ font-size: 0.8rem; color: var(--muted); display: block; }}
    .metric-val {{ font-size: 1.15rem; font-weight: 700; }}
    .table-wrapper {{
      overflow: auto;
      max-inline-size: 100%;
      max-block-size: min(460px, 70vh);
      container-type: inline-size;
      border: 1px solid var(--border);
      border-radius: 0.5rem;
    }}
    table {{
      inline-size: 100%;
      border-collapse: separate;
      border-spacing: 0;
      --label-2: "Janela";
      --label-3: "Componente";
      --label-4: "Pacing";
      --label-5: "Narração";
      --label-6: "Ação Visual";
    }}
    caption {{
      text-align: start;
      padding: 0.75rem;
      font-weight: 700;
      background: var(--surface-alt);
    }}
    th, td {{
      padding: 0.65rem 0.75rem;
      text-align: start;
      border-block-end: 1px solid var(--border);
      vertical-align: top;
    }}
    thead {{
      position: sticky;
      inset-block-start: 0;
      z-index: 1;
      background: var(--surface-alt);
    }}
    tbody th {{
      position: sticky;
      inset-inline-start: 0;
      background: var(--surface);
    }}
    @container (width < 600px) {{
      table, thead, tbody, tr, th, td {{ display: block; }}
      thead {{ display: none; }}
      tr {{ margin-block-end: 1rem; border: 1px solid var(--border); }}
      tbody th {{
        position: sticky;
        inset-block-start: 0;
        z-index: 2;
        background: var(--surface-alt);
      }}
      td:nth-child(2)::before {{ content: var(--label-2) ": "; font-weight: 600; }}
      td:nth-child(3)::before {{ content: var(--label-3) ": "; font-weight: 600; }}
      td:nth-child(4)::before {{ content: var(--label-4) ": "; font-weight: 600; }}
      td:nth-child(5)::before {{ content: var(--label-5) ": "; font-weight: 600; }}
      td:nth-child(6)::before {{ content: var(--label-6) ": "; font-weight: 600; }}
    }}
    .field {{
      display: flex;
      flex-direction: column;
      gap: 0.3rem;
      margin-block-end: 1rem;
    }}
    label {{ font-weight: 600; }}
    input[type="text"], textarea {{
      font: inherit;
      font-size: max(1rem, 1em);
      padding: 0.7rem;
      min-block-size: 48px;
      border-radius: 0.4rem;
      border: 1px solid #94a3b8;
      background: #0b1120;
      color: var(--text);
      inline-size: 100%;
    }}
    input:user-invalid, textarea:user-invalid {{
      border-color: #f87171;
    }}
    input:focus-visible,
    textarea:focus-visible,
    button:focus-visible,
    .table-wrapper:focus-visible {{
      outline: 3px solid var(--accent);
      outline-offset: 2px;
    }}
    fieldset {{
      border: 1px solid var(--border);
      border-radius: 0.5rem;
      padding: 0.75rem 1rem;
      margin-block-end: 1rem;
    }}
    .radio-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 1rem;
      align-items: center;
    }}
    .radio-item {{
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      min-block-size: 48px;
    }}
    .btn-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-block-start: 1rem;
    }}
    button {{
      font: inherit;
      font-size: 1rem;
      font-weight: 700;
      min-block-size: 48px;
      padding: 0.75rem 1.25rem;
      border-radius: 0.5rem;
      border: 1px solid transparent;
      color: #fff;
      cursor: pointer;
    }}
    .btn-secondary {{ background: var(--surface-alt); border-color: var(--border); }}
    .btn-approve {{ background: var(--approve); }}
    .btn-revise {{ background: var(--revise); }}
    .btn-abort {{ background: var(--abort); }}
    #form-status {{
      margin-block-start: 0.75rem;
      font-weight: 600;
      color: var(--accent);
    }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>M-05 — Revisão HITL #03: {_esc(ep_id)}</h1>
      <span>
        Programa: <strong>{_esc(prog_id)}</strong> |
        Provedor: <strong>{_esc(provider)}</strong>
      </span>
    </div>
    <div>
      <span class="badge">Estágio: {_esc(stage)}</span>
      <span class="badge">Status: {_esc(status)}</span>
      <span class="badge">Portão: {_esc(active_gate_id)}</span>
    </div>
  </header>

  <main class="grid">
    <section aria-labelledby="player-heading">
      <div class="card">
        <h2 id="player-heading">Player 9:16 (Dailies / Master)</h2>
        <video id="hitl-video" controls preload="metadata" src="{video_src}">
          Seu navegador não suporta reprodução nativa HTML5 MP4.
        </video>
        <div class="btn-row">
          <button type="button" id="capture-timecode-btn" class="btn-secondary">
            Capturar Timecode Atual
          </button>
        </div>
      </div>

      <div class="card" aria-labelledby="finops-heading">
        <h2 id="finops-heading">FinOps &amp; EVM</h2>
        <div class="metrics">
          <div class="metric-box">
            <span class="metric-label">Gasto (USD)</span>
            <span class="metric-val">US$ {spent_usd:.2f} / {cap_usd:.2f}</span>
          </div>
          <div class="metric-box">
            <span class="metric-label">Gasto (BRL)</span>
            <span class="metric-val">R$ {spent_brl:.2f}</span>
          </div>
          <div class="metric-box">
            <span class="metric-label">Consumo / CPI</span>
            <span class="metric-val">{pct:.1f}% | CPI {cpi:.2f}</span>
          </div>
        </div>
      </div>

      <div class="card" aria-labelledby="shadow-heading">
        <h2 id="shadow-heading">Shadow Critic (#01 / #02)</h2>
        <p>
          <strong>Portão:</strong> {_esc(shadow_gate)} —
          <span class="badge">{_esc(shadow_decision)}</span>
        </p>
        <p>{_esc(shadow_rationale)}</p>
      </div>
    </section>

    <section aria-labelledby="beats-heading">
      <div class="card">
        <h2 id="beats-heading">Retention Blueprint (D-53B)</h2>
        <p>{_esc(pending_summary)}</p>
        <div tabindex="0" role="region" aria-labelledby="beats-caption" class="table-wrapper">
          <table>
            <caption id="beats-caption">
              Beats de Retenção MrBeast + Veritasium ({_esc(ep_id)})
            </caption>
            <thead>
              <tr>
                <th scope="col">Beat</th>
                <th scope="col">Janela</th>
                <th scope="col">Componente</th>
                <th scope="col">Pacing</th>
                <th scope="col">Narração</th>
                <th scope="col">Ação Visual</th>
              </tr>
            </thead>
            <tbody>
              {"".join(beat_rows_html)}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h2 id="hitl-form-heading">
          Deliberação de Portão (G-01) &amp; Notas por Timecode (G-02)
        </h2>
        <div aria-label="Histórico de Notas G-02">
          {g02_section_html}
        </div>
        <form
          id="hitl-decision-form"
          action="{action_url}"
          method="POST"
          aria-labelledby="hitl-form-heading"
        >
          <div class="field">
            <label for="shot_or_asset_id">Shot ou Beat ID (para nota G-02)</label>
            <input
              type="text"
              id="shot_or_asset_id"
              name="shot_or_asset_id"
              value="S01"
              autocorrect="off"
              autocapitalize="none"
              spellcheck="false"
              enterkeyhint="next"
            >
          </div>

          <div class="field">
            <label for="timecode_or_frame">Timecode / Frame (ex.: 00:02.400)</label>
            <input
              type="text"
              id="timecode_or_frame"
              name="timecode_or_frame"
              value="00:00.000"
              autocorrect="off"
              autocapitalize="none"
              spellcheck="false"
              enterkeyhint="next"
            >
          </div>

          <fieldset>
            <legend>Severidade da Nota (G-02)</legend>
            <div class="radio-row">
              <div class="radio-item">
                <input type="radio" id="sev-critica" name="severity" value="CRITICA" checked>
                <label for="sev-critica">Crítica</label>
              </div>
              <div class="radio-item">
                <input type="radio" id="sev-media" name="severity" value="MEDIA">
                <label for="sev-media">Média</label>
              </div>
              <div class="radio-item">
                <input type="radio" id="sev-polish" name="severity" value="POLISH">
                <label for="sev-polish">Polish</label>
              </div>
            </div>
          </fieldset>

          <div class="field">
            <label for="note">
              Observação Direcionada (opcional ao Aprovar; recomendada ao Revisar)
            </label>
            <textarea id="note" name="note" rows="3" maxlength="1000"></textarea>
          </div>

          <div class="btn-row">
            <button type="submit" name="decision" value="APPROVE" class="btn-approve">
              Aprovar
            </button>
            <button type="submit" name="decision" value="REVISE" class="btn-revise">
              Revisar
            </button>
            <button type="submit" name="decision" value="ABORT" class="btn-abort">
              Abortar
            </button>
          </div>
          <div id="form-status" role="status" aria-live="polite"></div>
        </form>
      </div>
    </section>
  </main>

  <script>
    (function () {{
      const video = document.getElementById("hitl-video");
      const captureBtn = document.getElementById("capture-timecode-btn");
      const tcInput = document.getElementById("timecode_or_frame");
      if (video && captureBtn && tcInput) {{
        captureBtn.addEventListener("click", function () {{
          const sec = Number(video.currentTime || 0);
          const mins = String(Math.floor(sec / 60)).padStart(2, "0");
          const rem = (sec % 60).toFixed(3).padStart(6, "0");
          tcInput.value = mins + ":" + rem;
        }});
      }}
    }})();
  </script>
</body>
</html>"""
