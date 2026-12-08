"""Presentation helpers. All dynamic text is HTML-escaped."""
from html import escape

import streamlit as st

CSS = """
<style>
.block-container {padding-top: 4.5rem; max-width: 1280px;}
.hero {background: linear-gradient(110deg, #0B1F44, #17427E); color: #fff; border-radius: 10px;
       padding: 20px 26px; margin-bottom: 8px;}
.hero h1 {color: #fff; font-size: 1.65rem; margin: 0; padding: 0;}
.hero p {margin: 4px 0 0; color: #C9D8F0; font-size: .9rem;}
.kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 14px; margin: 6px 0 18px;}
.kpi {background: #fff; border: 1px solid #DCE3EE; border-top: 4px solid #5B6B85; border-radius: 8px;
      padding: 14px 16px; color: #14213D;}
.kpi.good {border-top-color: #1B7F4B;} .kpi.warn {border-top-color: #B26A00;} .kpi.bad {border-top-color: #B3261E;}
.kpi .label {font-size: .74rem; letter-spacing: .06em; text-transform: uppercase; color: #52607A;}
.kpi .value {font-size: 1.7rem; font-weight: 700; line-height: 1.3;}
.kpi .sub {font-size: .82rem; color: #52607A;}
.kpi .tag {font-size: .76rem; font-weight: 700; margin-top: 6px;}
.kpi.good .tag {color: #1B7F4B;} .kpi.warn .tag {color: #8A5200;} .kpi.bad .tag {color: #B3261E;}
</style>
"""

TAGS = {"good": "✔ On track", "warn": "▲ Attention", "bad": "✖ Action required"}


def header(title, subtitle):
    st.markdown(CSS + f'<div class="hero"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',
                unsafe_allow_html=True)


def kpi_cards(cards):
    """cards: list of (label, value, sub, status) with status good|warn|bad. Status is shown as text too."""
    html = "".join(
        f'<div class="kpi {s}"><div class="label">{escape(a)}</div><div class="value">{escape(b)}</div>'
        f'<div class="sub">{escape(c)}</div><div class="tag">{TAGS[s]}</div></div>'
        for a, b, c, s in cards)
    st.markdown(f'<div class="kpis">{html}</div>', unsafe_allow_html=True)
