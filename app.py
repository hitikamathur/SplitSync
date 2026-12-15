import datetime
import decimal
import os
from decimal import Decimal
import streamlit as st
import pandas as pd
import plotly.express as px

import database
import auth
import logic
from logic import format_inr, compact_money, CATEGORIES
import seed
import styles

# Initialize SQLite database, run migrations, and seed sample user if needed
database.init_db()
seed.seed_demo_data()

# Page configuration
st.set_page_config(
    page_title="SplitSync",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Robust pure-HTML renderer using st.html
def render_html(html_str: str) -> None:
    cleaned = "".join(line.strip() for line in html_str.splitlines() if line.strip())
    st.html(cleaned)

# Inject custom styling
render_html(styles.get_app_css())

# Session state initialization
if "user" not in st.session_state:
    st.session_state.user = None
if "current_view" not in st.session_state:
    st.session_state.current_view = "dashboard"
if "selected_group_id" not in st.session_state:
    st.session_state.selected_group_id = None
if "group_tab" not in st.session_state:
    st.session_state.group_tab = "Balances"
if "create_group_mode" not in st.session_state:
    st.session_state.create_group_mode = False
if "show_user_menu" not in st.session_state:
    st.session_state.show_user_menu = False
if "active_settle_debt" not in st.session_state:
    st.session_state.active_settle_debt = None


# =========================================================================
# PAGE 1: LANDING PAGE (WHEN LOGGED OUT)
# =========================================================================
if st.session_state.user is None:
    # 1. Top Green Brand Bar
    render_html("""
        <div class="ss-global-topbar">
            <div class="ss-topbar-brand">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
                    <path d="M12 2L2 19.5H22L12 2Z" fill="white" opacity="0.95"/>
                    <path d="M12 8L6 18H18L12 8Z" fill="#0d9488"/>
                </svg>
                <span>SplitSync</span>
            </div>
            <div></div>
        </div>
    """)

    render_html("<div style='height: 32px;'></div>")

    # 2. Two-Column Layout (Matching Page 1 in Design Board)
    col_left, col_right = st.columns([1.1, 0.9])

    with col_left:
        render_html("""
            <div style="padding: 48px 24px 20px 32px;">
                <h1 class="landing-hero-title">
                    Split expenses.<br>Stay in sync.
                </h1>
                <p class="landing-hero-sub">
                    Manage shared expenses with friends, roommates and groups.
                </p>
            </div>
        """)

    with col_right:
        with st.container(border=True):
            auth_tab1, auth_tab2 = st.tabs(["Sign In", "Create Account"])

            # TAB 1: SIGN IN
            with auth_tab1:
                render_html("<h2 style='font-size: 22px; font-weight: 700; color: #0f172a; margin: 16px 0 20px 0;'>Sign In</h2>")
                with st.form("signin_form", clear_on_submit=False):
                    login_email = st.text_input("Email", placeholder="Enter your email address", key="login_email").strip()
                    login_password = st.text_input("Password", type="password", placeholder="Enter your password", key="login_password")
                    
                    signin_submit = st.form_submit_button("Sign In", use_container_width=True, type="primary")
                    if signin_submit:
                        if not login_email or not login_password:
                            st.error("Please provide both email address and password.")
                        else:
                            success, msg, user_data = auth.login_user(login_email, login_password)
                            if success:
                                st.session_state.user = user_data
                                st.session_state.current_view = "dashboard"
                                st.rerun()
                            else:
                                st.error(msg)

            # TAB 2: CREATE ACCOUNT
            with auth_tab2:
                render_html("<h2 style='font-size: 22px; font-weight: 700; color: #0f172a; margin: 16px 0 20px 0;'>Create Account</h2>")
                with st.form("register_form", clear_on_submit=False):
                    reg_name = st.text_input("Full Name", placeholder="Enter your full name", key="reg_name").strip()
                    reg_email = st.text_input("Email", placeholder="Enter your email address", key="reg_email").strip()
                    reg_phone = st.text_input("Phone Number", placeholder="Enter your phone number", key="reg_phone").strip()
                    reg_pw = st.text_input("Password", type="password", placeholder="Enter your password", key="reg_pw")
                    reg_pw_confirm = st.text_input("Confirm Password", type="password", placeholder="Confirm your password", key="reg_pw_confirm")

                    create_submit = st.form_submit_button("Create Account", use_container_width=True, type="primary")
                    if create_submit:
                        is_valid, err_msg = auth.validate_registration(reg_name, reg_email, reg_phone, reg_pw, reg_pw_confirm)
                        if not is_valid:
                            st.error(err_msg)
                        else:
                            success, msg, uid = auth.register_user(reg_name, reg_email, reg_phone, reg_pw)
                            if success:
                                st.success("Account created. Signing in...")
                                user_info = auth.get_user_by_id(uid)
                                st.session_state.user = user_info
                                st.session_state.current_view = "dashboard"
                                st.rerun()
                            else:
                                st.error(msg)

    st.stop()


# =========================================================================
# LOGGED-IN APPLICATION SHELL (PAGES 2 THROUGH 12)
# =========================================================================
current_user = st.session_state.user
uid = current_user['id']

# Session guard: Reset session state if the logged-in user changes
if st.session_state.get("_active_session_uid") != uid:
    st.session_state._active_session_uid = uid
    st.session_state.selected_group_id = None
    st.session_state.current_view = "dashboard"
    st.session_state.bill_items = []
    st.session_state.bill_tax_amt = 0.0
    st.session_state.bill_uploaded_name = None
    st.session_state.active_settle_debt = None
    st.session_state.show_send_reminder = False

# Fetch user's groups (strictly only groups where this user is an active member)
conn = database.get_connection()
c = conn.cursor()
c.execute("""
    SELECT g.id, g.name, g.category, g.description, g.owner, g.budget, g.budget_type
    FROM groups_data g
    JOIN members m ON m.group_id = g.id
    WHERE m.user_id = ?
    ORDER BY g.id
""", (uid,))
user_groups = [dict(r) for r in c.fetchall()]
user_group_ids = [g['id'] for g in user_groups]

# Security check: If selected_group_id is not in user's groups, clear it
if st.session_state.selected_group_id and st.session_state.selected_group_id not in user_group_ids:
    st.session_state.selected_group_id = None

# Fetch user's friends across groups (strictly members who share at least one group with this user)
c.execute("""
    SELECT DISTINCT u.id, u.name, u.email
    FROM users u
    JOIN members their ON their.user_id = u.id
    JOIN members mine ON mine.group_id = their.group_id
    WHERE mine.user_id = ? AND u.id <> ?
    ORDER BY u.name
""", (uid, uid))
friends = [dict(r) for r in c.fetchall()]
conn.close()

# 1. TOP BRAND BAR — Avatar circle with dropdown
user_initials = "".join([part[0].upper() for part in current_user['name'].split()[:2]]) or "U"
with st.container(key="ss_global_topbar_container"):
    c_brand, c_avatar = st.columns([10, 1])
    with c_brand:
        render_html(f"""
            <div style="display: flex; align-items: center; gap: 10px; height: 38px;">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
                    <path d="M12 2L2 19.5H22L12 2Z" fill="white" opacity="0.95"/>
                    <path d="M12 8L6 18H18L12 8Z" fill="#0d9488"/>
                </svg>
                <span style="font-size: 20px; font-weight: 800; color: #ffffff; letter-spacing: -0.5px;">SplitSync</span>
            </div>
        """)
    with c_avatar:
        if st.button(user_initials, key="topbar_avatar_btn"):
            st.session_state.show_user_menu = not st.session_state.show_user_menu
            st.rerun()

# User dropdown panel (shown when avatar is clicked)
if st.session_state.show_user_menu:
    with st.container(key="ss_user_dropdown_panel"):
        render_html(f"""
            <div class="ss-dropdown-info">
                <div class="ss-dropdown-avatar">{user_initials}</div>
                <div>
                    <div class="ss-dropdown-name">{current_user['name']}</div>
                    <div class="ss-dropdown-email">{current_user.get('email', '')}</div>
                </div>
            </div>
        """)
        dd_col1, dd_col2 = st.columns(2)
        with dd_col1:
            if st.button("View Account", key="dd_view_account_btn", use_container_width=True):
                st.session_state.show_user_menu = False
                st.session_state.current_view = "account"
                st.rerun()
        with dd_col2:
            if st.button("Logout", key="dd_logout_btn", use_container_width=True):
                for k in list(st.session_state.keys()):
                    del st.session_state[k]
                st.session_state.user = None
                st.rerun()

# 2. LEFT SIDEBAR NAVIGATION (Matching pages 2-12)
with st.sidebar:
    # Navigation Links
    dash_active = "background-color: #f0fdfa; color: #0d9488; font-weight: 700;" if st.session_state.current_view == "dashboard" else ""
    act_active = "background-color: #f0fdfa; color: #0d9488; font-weight: 700;" if st.session_state.current_view == "recent_activity" else ""
    exp_active = "background-color: #f0fdfa; color: #0d9488; font-weight: 700;" if st.session_state.current_view == "all_expenses" else ""
    ins_active = "background-color: #f0fdfa; color: #0d9488; font-weight: 700;" if st.session_state.current_view == "insights" else ""

    if st.button("Dashboard", key="nav_dash", use_container_width=True):
        st.session_state.current_view = "dashboard"
        st.rerun()

    if st.button("Recent Activity", key="nav_act", use_container_width=True):
        st.session_state.current_view = "recent_activity"
        st.rerun()

    if st.button("All Expenses", key="nav_exp", use_container_width=True):
        st.session_state.current_view = "all_expenses"
        st.rerun()

    if st.button("Spending Insights", key="nav_ins", use_container_width=True):
        st.session_state.current_view = "insights"
        st.rerun()

    # GROUPS Section
    c_gtitle, c_gadd = st.columns([1.2, 1.8])
    with c_gtitle:
        render_html("<div class='sidebar-section-heading'>GROUPS</div>")
    with c_gadd:
        if st.button("+ Create", key="sb_add_grp", use_container_width=True):
            st.session_state.current_view = "groups"
            st.session_state.create_group_mode = True
            st.rerun()

    for g in user_groups:
        g_net = logic.get_user_net_balance(uid, g['id'])
        if g_net < 0:
            bal_tag = f" • Owe {format_inr(-g_net)}"
        elif g_net > 0:
            bal_tag = f" • +{format_inr(g_net)}"
        else:
            bal_tag = ""
        if st.button(f"{g['name']}{bal_tag}", key=f"sb_grp_{g['id']}", use_container_width=True):
            st.session_state.selected_group_id = g['id']
            st.session_state.current_view = "group_details"
            st.rerun()

    # FRIENDS Section
    render_html("<div class='sidebar-section-heading'>FRIENDS</div>")
    for fr in friends:
        fr_init = "".join([p[0].upper() for p in fr['name'].split()[:2]])
        render_html(f"""
            <div style="display: flex; align-items: center; gap: 8px; padding: 6px 12px; font-size: 13.5px; color: #334155; font-weight: 500;">
                <span style="width: 22px; height: 22px; border-radius: 50%; background-color: #1e293b; color: white; display: inline-flex; align-items: center; justify-content: center; font-size: 10px; font-weight: 700;">{fr_init}</span>
                <span>{fr['name']}</span>
            </div>
        """)

    render_html("<hr style='margin: 20px 0 10px 0; border: none; border-top: 1px solid #e2e8f0;'>")


# =========================================================================
# PAGE 2: DASHBOARD
# =========================================================================
if st.session_state.current_view == "dashboard":
    # Header: Greeting & Quick Action Buttons
    c_head, c_actions = st.columns([6, 4])
    with c_head:
        render_html(f"""
            <div>
                <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">Welcome back, {current_user['name'].split()[0]}!</h1>
                <div style="font-size: 14px; color: #64748b; margin-top: 4px;">Here's an overview of your shared expenses.</div>
            </div>
        """)
    with c_actions:
        b1, b2, b3 = st.columns([1.2, 1, 1.2])
        with b1:
            if st.button("+ Add Expense", key="dash_add_exp_btn", type="primary", use_container_width=True):
                st.session_state.current_view = "add_expense"
                st.rerun()
        with b2:
            if st.button("+ Settle Up", key="dash_settle_btn", use_container_width=True):
                st.session_state.current_view = "settle_up"
                st.rerun()
        with b3:
            remind_open = st.session_state.get("show_send_reminder", False)
            btn_txt = "✕ Close" if remind_open else "Send Reminder"
            if st.button(btn_txt, key="dash_remind_btn", use_container_width=True):
                st.session_state.show_send_reminder = not remind_open
                st.rerun()

    render_html("<div style='height: 14px;'></div>")

    # Send Reminder Form when toggled
    if st.session_state.get("show_send_reminder", False):
        with st.container(border=True):
            render_html("""
                <div style="font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 2px;">Send Payment Reminder</div>
                <div style="font-size: 12.5px; color: #64748b; margin-bottom: 12px;">Dispatch an automated reminder and notification to a friend for an outstanding balance.</div>
            """)
            if not user_groups:
                st.info("You don't belong to any groups yet.")
            else:
                r_c1, r_c2 = st.columns(2)
                with r_c1:
                    rem_grp = st.selectbox("Select Group", options=user_groups, format_func=lambda x: x['name'], key="rem_grp_sel")
                
                # Fetch members in selected group excluding current user
                conn = database.get_connection()
                c = conn.cursor()
                c.execute("SELECT u.id, u.name, u.email FROM users u JOIN members m ON m.user_id = u.id WHERE m.group_id = ? AND u.id != ?", (rem_grp['id'], uid))
                rem_members = [dict(r) for r in c.fetchall()]
                conn.close()

                if not rem_members:
                    st.info("No other members in this group.")
                else:
                    with r_c2:
                        rem_user = st.selectbox("Select Member to Remind", options=rem_members, format_func=lambda x: f"{x['name']} ({x['email']})", key="rem_usr_sel")
                    
                    # Pre-fill amount with what they owe you if any
                    debts_in_grp = logic.calculate_simplified_debts(rem_grp['id'])
                    user_debt_to_me = next((d['amount'] for d in debts_in_grp if d['debtor_id'] == rem_user['id'] and d['creditor_id'] == uid), 0)
                    def_amount = float(user_debt_to_me / 100.0) if user_debt_to_me > 0 else 100.0

                    r_c3, r_c4 = st.columns([1.5, 2.5])
                    with r_c3:
                        rem_amt = st.number_input("Amount (INR)", min_value=1.0, value=def_amount, step=50.0, format="%.2f", key="rem_amt_input")
                    with r_c4:
                        rem_note = st.text_input("Custom Note / Message (Optional)", placeholder="e.g. Please clear your share for dinner", key="rem_note_input")

                    r_b1, r_b2 = st.columns([4, 1.5])
                    with r_b2:
                        if st.button("Dispatch Reminder", type="primary", use_container_width=True, key="submit_rem_btn"):
                            amt_paise = int(rem_amt * 100)
                            ok, msg, _ = logic.send_and_record_reminder(rem_grp['id'], rem_user['id'], uid, amt_paise, rem_note)
                            if ok:
                                st.success(f"Payment reminder dispatched to {rem_user['name']}!")
                                st.session_state.show_send_reminder = False
                                st.rerun()
                            else:
                                st.error(msg)
        render_html("<div style='height: 14px;'></div>")

    # 3 Metric KPI Cards
    user_grp_balances = [logic.get_user_net_balance(uid, g['id']) for g in user_groups]
    total_you_owe = sum(-b for b in user_grp_balances if b < 0)
    total_you_are_owed = sum(b for b in user_grp_balances if b > 0)
    net_overall = total_you_are_owed - total_you_owe

    k1, k2, k3 = st.columns(3)
    with k1:
        net_str = f"+{format_inr(net_overall)}" if net_overall > 0 else (f"-{format_inr(-net_overall)}" if net_overall < 0 else "₹0.00")
        render_html(f"""
            <div class="kpi-metric-box">
                <div class="kpi-metric-title">Net Balance</div>
                <div class="kpi-metric-num" style="color: {'#0d9488' if net_overall >= 0 else '#e53e3e'};">{net_str}</div>
            </div>
        """)
    with k2:
        render_html(f"""
            <div class="kpi-metric-box">
                <div class="kpi-metric-title">You Owe</div>
                <div class="kpi-metric-num" style="color: #e53e3e;">{format_inr(total_you_owe)}</div>
            </div>
        """)
    with k3:
        render_html(f"""
            <div class="kpi-metric-box">
                <div class="kpi-metric-title">You Are Owed</div>
                <div class="kpi-metric-num" style="color: #0d9488;">{format_inr(total_you_are_owed)}</div>
            </div>
        """)

    render_html("<div style='height: 14px;'></div>")

    # Payment Reminders Bar (Matching Page 2 in design board)
    incoming_reminders = logic.get_user_incoming_reminders(uid)
    if incoming_reminders:
        for rem in incoming_reminders:
            with st.container(border=True):
                c_rem_l, c_rem_r = st.columns([5, 1])
                with c_rem_l:
                    render_html(f"""
                        <div style="display: flex; align-items: center; gap: 12px;">
                            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#0d9488" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
                            <div>
                                <div style="font-size: 13.5px; font-weight: 700; color: #991b1b;">Payment Reminders</div>
                                <div style="font-size: 13px; color: #991b1b;">{rem['creditor_name']} requested {format_inr(rem['amount'])} for {rem['message'] or rem['group_name']}</div>
                            </div>
                        </div>
                    """)
                with c_rem_r:
                    with st.container(key=f"settle_btn_wrap_{rem['id']}"):
                        if st.button("Settle", key=f"settle_rem_{rem['id']}", use_container_width=True):
                            # Pre-fill the settle up form with this reminder's details
                            st.session_state.active_settle_debt = {
                                "debtor_id":    rem['debtor_id'],
                                "debtor_name":  current_user['name'],
                                "creditor_id":  rem['creditor_id'],
                                "creditor_name": rem['creditor_name'],
                                "amount":       rem['amount'],
                                "from_reminder": True,
                            }
                            st.session_state.selected_group_id = rem['group_id']
                            st.session_state.current_view = "settle_up"
                            st.rerun()

    # YOUR GROUPS Section
    c_gt, c_gv = st.columns([4, 1.6])
    with c_gt:
        render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; letter-spacing: 0.5px; margin: 16px 0 10px 0;'>YOUR GROUPS</div>")
    with c_gv:
        if st.button("View all →", key="view_all_groups", use_container_width=True):
            st.session_state.current_view = "groups"
            st.session_state.create_group_mode = False
            st.rerun()

    if user_groups:
        for row_i in range(0, len(user_groups), 2):
            row_groups = user_groups[row_i:row_i+2]
            cols = st.columns(2)
            for col_i, g in enumerate(row_groups):
                gid = g['id']
                g_net = logic.get_user_net_balance(uid, gid)
                b_info = logic.get_group_budget_status(gid)
                conn = database.get_connection()
                c_m = conn.cursor()
                c_m.execute("SELECT COUNT(*) FROM members WHERE group_id = ?", (gid,))
                m_count = c_m.fetchone()[0]
                conn.close()

                if g_net < 0:
                    badge_color = "#e53e3e"
                    badge_bg = "#fef2f2"
                    badge_border = "#fecaca"
                    badge_text = f"You owe {format_inr(-g_net)}"
                elif g_net > 0:
                    badge_color = "#0d9488"
                    badge_bg = "#f0fdfa"
                    badge_border = "#99f6e4"
                    badge_text = f"You are owed {format_inr(g_net)}"
                else:
                    badge_color = "#64748b"
                    badge_bg = "#f8fafc"
                    badge_border = "#e2e8f0"
                    badge_text = "Settled up (₹0.00)"

                with cols[col_i]:
                    with st.container(border=True):
                        render_html(f"""
                            <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                                <div>
                                    <div style="font-size: 16px; font-weight: 700; color: #0f172a;">{g['name']}</div>
                                    <div style="font-size: 12px; color: #64748b;">{m_count} members &bull; {g['category'] or 'General'}</div>
                                </div>
                                <div>
                                    <span style="display: inline-block; padding: 3px 9px; font-size: 12px; font-weight: 700; color: {badge_color}; background-color: {badge_bg}; border: 1px solid {badge_border}; border-radius: 9999px;">
                                        {badge_text}
                                    </span>
                                </div>
                            </div>
                        """)
                        if b_info['budget_paise'] > 0:
                            util = min(100.0, b_info['utilization_pct'])
                            render_html(f"""
                                <div style="background-color: #e2e8f0; border-radius: 4px; height: 6px; width: 100%; overflow: hidden; margin: 10px 0 6px 0;">
                                    <div style="background-color: {'#e53e3e' if b_info['total_spent_paise'] > b_info['budget_paise'] else '#0d9488'}; width: {util}%; height: 100%; border-radius: 4px;"></div>
                                </div>
                                <div style="display: flex; justify-content: space-between; font-size: 11.5px; color: #64748b; margin-bottom: 8px;">
                                    <span>{util:.0f}% used &bull; {b_info.get('budget_type_label', 'Budget')}</span>
                                    <span>{format_inr(b_info['remaining_paise']) if b_info['remaining_paise'] >= 0 else 'Over by ' + format_inr(-b_info['remaining_paise'])}</span>
                                </div>
                            """)
                        else:
                            render_html("""
                                <div style="font-size: 11.5px; color: #94a3b8; margin: 10px 0 8px 0;">No target budget set</div>
                            """)
                        if st.button("Open Group", key=f"open_dash_g_{gid}", use_container_width=True):
                            st.session_state.selected_group_id = gid
                            st.session_state.current_view = "group_details"
                            st.rerun()
    else:
        with st.container(border=True):
            render_html("""
                <div style="padding: 18px 12px; text-align: center;">
                    <div style="font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 4px;">No groups yet</div>
                    <div style="font-size: 13px; color: #64748b; margin-bottom: 14px;">Create your first group to start splitting bills and shared expenses with friends or flatmates.</div>
                </div>
            """)
            c_eg1, c_eg2, c_eg3 = st.columns([1.5, 2, 1.5])
            with c_eg2:
                if st.button("+ Create Your First Group", type="primary", use_container_width=True, key="btn_create_first_grp"):
                    st.session_state.current_view = "groups"
                    st.session_state.create_group_mode = True
                    st.rerun()


# =========================================================================
# PAGE 3: GROUPS LISTING
# =========================================================================
elif st.session_state.current_view == "groups":
    c_gh, c_gb = st.columns([3.8, 1.8])
    with c_gh:
        render_html("""
            <div>
                <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">Groups</h1>
                <div style="font-size: 14px; color: #64748b; margin-top: 4px;">Manage your shared expenses and group balances.</div>
            </div>
        """)
    with c_gb:
        if not st.session_state.create_group_mode:
            if st.button("+ Create Group", type="primary", use_container_width=True):
                st.session_state.create_group_mode = True

    # Create Group Form if toggled
    if st.session_state.create_group_mode:
        with st.container(border=True):
            st.markdown("### Create New Group")
            with st.form("new_grp_form"):
                gname = st.text_input("Group Name *")
                gcat = st.selectbox("Category", ["Travel", "Home", "Friends", "Work", "Family", "Other"])
                gdesc = st.text_input("Description (optional)")
                c_bg_amt, c_bg_typ = st.columns([3, 2])
                with c_bg_amt:
                    gbudget = st.number_input("Target Budget (INR, 0 for None)", min_value=0.0, step=1000.0, format="%.2f", value=0.0)
                with c_bg_typ:
                    gbudget_type_sel = st.selectbox("Budget Period", ["No Budget", "Monthly", "Yearly", "Total (All Time)"], index=0)
                sub = st.form_submit_button("Create Group", type="primary")
                if sub:
                    if not gname.strip():
                        st.error("Group name is required.")
                    else:
                        if gbudget_type_sel == "No Budget" or gbudget <= 0:
                            b_paise = 0
                            b_type = "total"
                        else:
                            b_paise = int((Decimal(str(gbudget)) * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))
                            b_type = "monthly" if "Monthly" in gbudget_type_sel else ("yearly" if "Yearly" in gbudget_type_sel else "total")
                        conn = database.get_connection()
                        with conn:
                            cur = conn.cursor()
                            cur.execute("INSERT INTO groups_data (name, category, description, owner, budget, budget_type) VALUES (?, ?, ?, ?, ?, ?)",
                                        (gname.strip(), gcat, gdesc.strip(), uid, b_paise, b_type))
                            new_gid = cur.lastrowid
                            cur.execute("INSERT INTO members (group_id, user_id) VALUES (?, ?)", (new_gid, uid))
                        conn.close()
                        st.session_state.create_group_mode = False
                        st.session_state.selected_group_id = new_gid
                        st.session_state.current_view = "group_details"
                        st.rerun()

    render_html("<div style='height: 16px;'></div>")

    # 2x2 Grid of Group Cards (Matching Page 3)
    if not user_groups:
        st.info("No groups created yet.")
    else:
        for row_i in range(0, len(user_groups), 2):
            g_cols = st.columns(2)
            for col_i in range(2):
                idx = row_i + col_i
                if idx < len(user_groups):
                    g = user_groups[idx]
                    gid = g['id']
                    g_net = logic.get_user_net_balance(uid, gid)
                    b_info = logic.get_group_budget_status(gid)
                    conn = database.get_connection()
                    c_m = conn.cursor()
                    c_m.execute("SELECT COUNT(*) FROM members WHERE group_id = ?", (gid,))
                    m_count = c_m.fetchone()[0]
                    conn.close()

                    with g_cols[col_i]:
                        with st.container(border=True):
                            if g_net < 0:
                                badge_color = "#e53e3e"
                                badge_bg = "#fef2f2"
                                badge_border = "#fecaca"
                                badge_text = f"You owe {format_inr(-g_net)}"
                            elif g_net > 0:
                                badge_color = "#0d9488"
                                badge_bg = "#f0fdfa"
                                badge_border = "#99f6e4"
                                badge_text = f"You are owed {format_inr(g_net)}"
                            else:
                                badge_color = "#64748b"
                                badge_bg = "#f8fafc"
                                badge_border = "#e2e8f0"
                                badge_text = "Settled up (₹0.00)"

                            render_html(f"""
                                <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                                    <div>
                                        <div style="font-size: 17px; font-weight: 700; color: #0f172a;">{g['name']}</div>
                                        <div style="font-size: 12.5px; color: #64748b;">{g['category'] or 'General'} &bull; {m_count} members</div>
                                    </div>
                                    <div>
                                        <span style="display: inline-block; padding: 3px 9px; font-size: 12px; font-weight: 700; color: {badge_color}; background-color: {badge_bg}; border: 1px solid {badge_border}; border-radius: 9999px;">
                                            {badge_text}
                                        </span>
                                    </div>
                                </div>
                            """)
                            if b_info['budget_paise'] > 0:
                                util = min(100.0, b_info['utilization_pct'])
                                render_html(f"""
                                    <div style="background-color: #e2e8f0; border-radius: 4px; height: 6px; width: 100%; overflow: hidden; margin: 12px 0 6px 0;">
                                        <div style="background-color: {'#e53e3e' if b_info['total_spent_paise'] > b_info['budget_paise'] else '#0d9488'}; width: {util}%; height: 100%; border-radius: 4px;"></div>
                                    </div>
                                    <div style="display: flex; justify-content: space-between; font-size: 12px; color: #64748b; margin-bottom: 8px;">
                                        <span>{util:.0f}% used &bull; {b_info.get('budget_type_label', 'Budget')}</span>
                                        <span>{format_inr(b_info['remaining_paise']) if b_info['remaining_paise'] >= 0 else 'Over by ' + format_inr(-b_info['remaining_paise'])}</span>
                                    </div>
                                """)
                            else:
                                render_html("""
                                    <div style="font-size: 12px; color: #94a3b8; margin: 12px 0 8px 0;">No target budget set</div>
                                """)
                            if st.button("Open Group", key=f"open_listing_g_{gid}", use_container_width=True):
                                st.session_state.selected_group_id = gid
                                st.session_state.current_view = "group_details"
                                st.rerun()


# =========================================================================
# PAGES 4, 5, 6: GROUP DETAILS (BALANCES, EXPENSES, BUDGET, MEMBERS)
# =========================================================================
elif st.session_state.current_view == "group_details":
    selected_gid = st.session_state.selected_group_id
    if not selected_gid or selected_gid not in user_group_ids:
        st.error("You are not a member of this group.")
        st.session_state.selected_group_id = None
        st.session_state.current_view = "dashboard"
        st.rerun()

    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT g.id, g.name, g.category, g.description, g.owner, g.budget, g.budget_type 
        FROM groups_data g 
        JOIN members m ON m.group_id = g.id 
        WHERE g.id = ? AND m.user_id = ?
    """, (selected_gid, uid))
    row = c.fetchone()
    curr_grp = dict(row) if row else None
    c.execute("SELECT COUNT(*) FROM members WHERE group_id = ?", (selected_gid,))
    m_count = c.fetchone()[0]
    conn.close()

    if not curr_grp:
        st.error("You are not a member of this group.")
        st.session_state.selected_group_id = None
        st.session_state.current_view = "dashboard"
        st.rerun()

    # Header with Group Title & "+ Add Member" Button
    c_ghead, c_gbtn = st.columns([3.8, 1.8])
    with c_ghead:
        render_html(f"""
            <div>
                <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">{curr_grp['name']}</h1>
                <div style="font-size: 14px; color: #64748b; margin-top: 4px;">{m_count} members &bull; {curr_grp['category'] or 'Group'}</div>
            </div>
        """)
    with c_gbtn:
        is_adding = st.session_state.get("show_add_mem_panel", False)
        btn_txt = "✕ Close" if is_adding else "+ Add Member"
        if st.button(btn_txt, key="btn_add_mem_top", type="secondary" if is_adding else "primary", use_container_width=True):
            st.session_state.show_add_mem_panel = not is_adding
            st.rerun()

    # Expandable Add Member Panel right below header
    if st.session_state.get("show_add_mem_panel", False):
        with st.container(border=True):
            render_html(f"""
                <div style="font-size: 16px; font-weight: 800; color: #0f172a; margin-bottom: 4px;">
                    Add Member to {curr_grp['name']}
                </div>
                <div style="font-size: 13px; color: #64748b; margin-bottom: 12px;">
                    Select an existing registered user or invite a new member by entering their details.
                </div>
            """)
            eligible_users = logic.get_eligible_users_for_group(selected_gid)
            if eligible_users:
                st.markdown("**Option 1: Choose from registered users**")
                c_sel, c_add = st.columns([4, 1.5])
                with c_sel:
                    chosen_cand = st.selectbox(
                        "Registered User",
                        options=eligible_users,
                        format_func=lambda u: f"{u['name']} ({u['email']})",
                        key="panel_cand_sel",
                        label_visibility="collapsed"
                    )
                with c_add:
                    if st.button("Add to Group", key="panel_add_cand_btn", type="primary", use_container_width=True):
                        ok, msg = logic.add_member_to_group(
                            group_id=selected_gid,
                            email=chosen_cand['email'],
                            name=chosen_cand['name'],
                            added_by_name=current_user['name']
                        )
                        if ok:
                            st.success(msg)
                            st.session_state.show_add_mem_panel = False
                            st.rerun()
                        else:
                            st.error(msg)
                render_html("<div style='margin: 12px 0 8px 0; border-top: 1px dashed #cbd5e1;'></div>")

            st.markdown("**Option 2: Add by Name & Email**")
            with st.form("panel_add_new_member_form"):
                c_p_n, c_p_e = st.columns(2)
                with c_p_n:
                    p_name = st.text_input("Full Name", placeholder="e.g. Rahul Sharma")
                with c_p_e:
                    p_email = st.text_input("Email Address *", placeholder="e.g. rahul@example.com")
                c_p_ph, c_p_sub = st.columns([2.5, 1.5])
                with c_p_ph:
                    p_phone = st.text_input("Phone Number (optional)", placeholder="e.g. 9876543210")
                with c_p_sub:
                    render_html("<div style='height: 28px;'></div>")
                    sub_panel = st.form_submit_button("Add Member", type="primary", use_container_width=True)
                if sub_panel:
                    if not p_email.strip():
                        st.error("Email address is required.")
                    else:
                        ok, msg = logic.add_member_to_group(
                            group_id=selected_gid,
                            email=p_email.strip(),
                            name=p_name.strip(),
                            phone=p_phone.strip(),
                            added_by_name=current_user['name']
                        )
                        if ok:
                            st.success(msg)
                            st.session_state.show_add_mem_panel = False
                            st.rerun()
                        else:
                            st.error(msg)

    user_grp_net = logic.get_user_net_balance(uid, selected_gid)
    if user_grp_net < 0:
        banner_bg = "#fef2f2"
        banner_border = "#fecaca"
        banner_text_color = "#991b1b"
        banner_title = f"You owe {format_inr(-user_grp_net)} overall in this group"
    elif user_grp_net > 0:
        banner_bg = "#f0fdfa"
        banner_border = "#99f6e4"
        banner_text_color = "#0f766e"
        banner_title = f"You are owed {format_inr(user_grp_net)} overall in this group"
    else:
        banner_bg = "#f8fafc"
        banner_border = "#e2e8f0"
        banner_text_color = "#334155"
        banner_title = "You are all settled up (₹0.00)"

    render_html(f"""
        <div style="background-color: {banner_bg}; border: 1px solid {banner_border}; border-radius: 8px; padding: 10px 16px; margin: 10px 0 16px 0;">
            <div style="font-size: 14.5px; font-weight: 800; color: {banner_text_color};">{banner_title}</div>
        </div>
    """)

    render_html("<div style='height: 4px;'></div>")

    # 4 Sub-Tabs matching Pages 4, 5, 6
    gtab1, gtab2, gtab3, gtab4 = st.tabs(["Balances", "Expenses", "Budget", "Members"])

    # TAB 1: BALANCES (PAGE 4)
    with gtab1:
        col_b_left, col_b_right = st.columns([6, 4])
        with col_b_left:
            simplified_debts = logic.calculate_simplified_debts(selected_gid)
            my_debts = [d for d in simplified_debts if d['debtor_id'] == uid or d['creditor_id'] == uid]
            other_debts = [d for d in simplified_debts if d['debtor_id'] != uid and d['creditor_id'] != uid]

            render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin-bottom: 10px; letter-spacing: 0.5px;'>SETTLEMENT PLAN</div>")

            if not simplified_debts:
                with st.container(border=True):
                    render_html("""
                        <div style="padding: 16px; text-align: center;">
                            <div style="font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 2px;">All Settled Up</div>
                            <div style="font-size: 13px; color: #64748b;">No outstanding balances or payments needed in this group.</div>
                        </div>
                    """)
            else:
                if my_debts:
                    render_html("<div style='font-size: 12px; font-weight: 700; color: #0f766e; margin-bottom: 6px;'>YOUR PAYMENTS & COLLECTIONS</div>")
                    for d_idx, d in enumerate(my_debts):
                        with st.container(border=True):
                            if d['debtor_id'] == uid:
                                # You owe someone
                                c_dl, c_dr = st.columns([4.2, 1.6])
                                with c_dl:
                                    cred_init = "".join([p[0].upper() for p in d['creditor_name'].split()[:2]])
                                    render_html(f"""
                                        <div style="display: flex; align-items: center; gap: 10px; padding-top: 4px;">
                                            <span style="width: 32px; height: 32px; border-radius: 50%; background-color: #ef4444; color: white; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;">{cred_init}</span>
                                            <div>
                                                <div style="font-size: 13.5px; font-weight: 600; color: #334155;">You owe <b style="color: #0f172a;">{d['creditor_name']}</b></div>
                                                <div style="font-size: 15px; font-weight: 800; color: #e53e3e;">{format_inr(d['amount'])}</div>
                                            </div>
                                        </div>
                                    """)
                                with c_dr:
                                    if st.button("Settle Up", key=f"btn_settle_my_debt_{d_idx}_{d['creditor_id']}", type="primary", use_container_width=True):
                                        st.session_state.active_settle_debt = {
                                            "debtor_id": uid,
                                            "debtor_name": current_user['name'],
                                            "creditor_id": d['creditor_id'],
                                            "creditor_name": d['creditor_name'],
                                            "amount": d['amount'],
                                            "from_reminder": False
                                        }
                                        st.session_state.selected_group_id = selected_gid
                                        st.session_state.current_view = "settle_up"
                                        st.rerun()
                            else:
                                # Someone owes you
                                c_dl, c_dr = st.columns([4.2, 1.6])
                                with c_dl:
                                    deb_init = "".join([p[0].upper() for p in d['debtor_name'].split()[:2]])
                                    render_html(f"""
                                        <div style="display: flex; align-items: center; gap: 10px; padding-top: 4px;">
                                            <span style="width: 32px; height: 32px; border-radius: 50%; background-color: #0d9488; color: white; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;">{deb_init}</span>
                                            <div>
                                                <div style="font-size: 13.5px; font-weight: 600; color: #334155;"><b style="color: #0f172a;">{d['debtor_name']}</b> owes you</div>
                                                <div style="font-size: 15px; font-weight: 800; color: #0d9488;">{format_inr(d['amount'])}</div>
                                            </div>
                                        </div>
                                    """)
                                with c_dr:
                                    if st.button("Remind", key=f"btn_remind_deb_{d_idx}_{d['debtor_id']}", use_container_width=True):
                                        ok, msg, _ = logic.send_and_record_reminder(selected_gid, d['debtor_id'], uid, d['amount'])
                                        if ok:
                                            st.success(f"Payment reminder sent to {d['debtor_name']}!")
                                            st.rerun()
                                        else:
                                            st.error(msg)

                if other_debts:
                    render_html("<div style='height: 10px;'></div>")
                    show_other_key = f"show_other_debts_{selected_gid}"
                    is_shown = st.session_state.get(show_other_key, False)
                    btn_label = "Hide other group settlements" if is_shown else f"View other group settlements ({len(other_debts)})"
                    if st.button(btn_label, key=f"btn_toggle_other_{selected_gid}", use_container_width=True):
                        st.session_state[show_other_key] = not is_shown
                        st.rerun()

                    if is_shown:
                        render_html("<div style='font-size: 12px; font-weight: 700; color: #64748b; margin: 10px 0 6px 0;'>OTHER GROUP SETTLEMENTS</div>")
                        for od in other_debts:
                            with st.container(border=True):
                                render_html(f"""
                                    <div style="display: flex; justify-content: space-between; align-items: center; padding: 2px 0;">
                                        <div style="font-size: 13.5px; color: #334155;">
                                            <span style="font-weight: 700; color: #0f172a;">{od['debtor_name']}</span> owes <span style="font-weight: 700; color: #0f172a;">{od['creditor_name']}</span>
                                        </div>
                                        <span style="font-size: 13.5px; font-weight: 700; color: #475569;">{format_inr(od['amount'])}</span>
                                    </div>
                                """)

            # Individual Member Balances Section
            render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin: 20px 0 10px 0; letter-spacing: 0.5px;'>ALL MEMBER BALANCES</div>")
            balances = logic.get_group_balances(selected_gid)
            for m in balances:
                if m['id'] == uid:
                    continue

                pw = logic.get_pairwise_balance(uid, m['id'], selected_gid)
                init = "".join([p[0].upper() for p in m['name'].split()[:2]])

                if pw < 0:
                    badge_color = "#e53e3e"
                    badge_bg = "#fef2f2"
                    badge_border = "#fecaca"
                    badge_txt = f"You owe {format_inr(-pw)}"
                elif pw > 0:
                    badge_color = "#0d9488"
                    badge_bg = "#f0fdfa"
                    badge_border = "#99f6e4"
                    badge_txt = f"Owes you {format_inr(pw)}"
                else:
                    badge_color = "#64748b"
                    badge_bg = "#f8fafc"
                    badge_border = "#e2e8f0"
                    badge_txt = "Settled up"

                render_html(f"""
                    <div style="display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; border-bottom: 1px solid #f1f5f9; border-radius: 6px; margin-bottom: 4px;">
                        <div style="display: flex; align-items: center; gap: 10px;">
                            <span style="width: 28px; height: 28px; border-radius: 50%; background-color: #1e293b; color: white; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;">{init}</span>
                            <span style="font-size: 14px; font-weight: 600; color: #0f172a;">{m['name']}</span>
                        </div>
                        <span style="font-size: 12.5px; font-weight: 700; color: {badge_color}; background-color: {badge_bg}; border: 1px solid {badge_border}; padding: 3px 10px; border-radius: 9999px;">
                            {badge_txt}
                        </span>
                    </div>
                """)

        with col_b_right:
            # Budget Progress Card
            b_info = logic.get_group_budget_status(selected_gid)
            render_html(f"""
                <div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;'>
                    <span style='font-size: 13px; font-weight: 800; color: #475569;'>BUDGET PROGRESS</span>
                    <span style='font-size: 11px; font-weight: 700; color: #0d9488; background: #ccfbf1; padding: 2px 7px; border-radius: 4px;'>{b_info.get("budget_type_label", "Total Budget")}</span>
                </div>
            """)
            with st.container(border=True):
                spent_amt = b_info['total_spent_paise']
                budget_amt = b_info['budget_paise']
                util_pct = min(100.0, (spent_amt * 100.0 / budget_amt)) if budget_amt > 0 else 0
                if budget_amt > 0:
                    render_html(f"""
                        <div style="font-size: 16px; font-weight: 800; color: #0f172a; margin-bottom: 2px;">
                            {format_inr(spent_amt)} <span style="font-size: 13px; font-weight: 500; color: #64748b;">/ {format_inr(budget_amt)}</span>
                        </div>
                        <div style="font-size: 11.5px; color: #64748b; margin-bottom: 6px;">Period: {b_info.get('period_label', 'All Time')}</div>
                        <div style="background-color: #e2e8f0; border-radius: 4px; height: 8px; width: 100%; overflow: hidden; margin: 8px 0;">
                            <div style="background-color: {'#e53e3e' if spent_amt > budget_amt else '#0d9488'}; width: {util_pct}%; height: 100%; border-radius: 4px;"></div>
                        </div>
                        <div style="display: flex; justify-content: space-between; font-size: 12px; color: #64748b;">
                            <span>{util_pct:.0f}% used</span>
                            <span style="font-weight: 600; color: {'#e53e3e' if b_info['remaining_paise'] < 0 else '#0d9488'};">
                                {format_inr(b_info['remaining_paise']) if b_info['remaining_paise'] >= 0 else 'Over by ' + format_inr(-b_info['remaining_paise'])}
                            </span>
                        </div>
                    """)
                else:
                    render_html("""
                        <div style="font-size: 13px; color: #64748b; padding: 6px 0;">No target budget set for this group.</div>
                    """)

            # Group Actions Card
            render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin: 16px 0 10px 0;'>GROUP ACTIONS</div>")
            with st.container(border=True):
                if st.button("View Expenses", key="action_view_exp", use_container_width=True):
                    st.session_state.group_tab = "Expenses"
                if st.button("Set Budget", key="action_set_bud", use_container_width=True):
                    st.session_state.group_tab = "Budget"
                if curr_grp['owner'] == uid:
                    if st.button("Delete Group", key="action_del_grp", use_container_width=True):
                        conn = database.get_connection()
                        with conn:
                            cur = conn.cursor()
                            cur.execute("DELETE FROM groups_data WHERE id = ?", (selected_gid,))
                        conn.close()
                        st.session_state.current_view = "groups"
                        st.rerun()

    # TAB 2: EXPENSES (PAGE 5)
    with gtab2:
        c_exp_t, c_exp_b = st.columns([3.8, 1.8])
        with c_exp_t:
            render_html("<div style='font-size: 14px; font-weight: 700; color: #0f172a;'>Expenses Recorded in this Group</div>")
        with c_exp_b:
            if st.button("+ Add Expense", key="btn_add_exp_in_grp", type="primary", use_container_width=True):
                st.session_state.current_view = "add_expense"
                st.rerun()

        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT e.id, e.title, e.amount, e.date, e.category, u.name as payer_name
            FROM expenses e
            JOIN users u ON u.id = e.paid_by
            WHERE e.group_id = ?
            ORDER BY e.date DESC, e.id DESC
        """, (selected_gid,))
        grp_expenses = [dict(r) for r in c.fetchall()]
        conn.close()

        if not grp_expenses:
            st.info("No expenses recorded in this group.")
        else:
            exp_table_df = pd.DataFrame([
                {
                    "Expense": e['title'],
                    "Paid By": e['payer_name'],
                    "Category": e['category'] or 'General',
                    "Date": e['date'],
                    "Amount": format_inr(e['amount'])
                }
                for e in grp_expenses
            ])
            st.table(exp_table_df)

    # TAB 3: BUDGET (PAGE 6)
    with gtab3:
        b_info = logic.get_group_budget_status(selected_gid)
        with st.container(border=True):
            spent_amt = b_info['total_spent_paise']
            budget_amt = b_info['budget_paise']
            rem_amt = b_info['remaining_paise']
            util_pct = min(100.0, b_info['utilization_pct']) if budget_amt > 0 else 0
            b_type_label = b_info.get('budget_type_label', 'Total Budget')
            p_label = b_info.get('period_label', 'All Time')
            all_time_spent = b_info.get('all_time_spent_paise', spent_amt)

            if budget_amt > 0:
                render_html(f"""
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                        <span style="font-size: 12px; font-weight: 700; color: #64748b; text-transform: uppercase;">Group Budget</span>
                        <span style="font-size: 11px; font-weight: 700; color: #0d9488; background: #ccfbf1; padding: 3px 8px; border-radius: 4px;">{b_type_label} &bull; {p_label}</span>
                    </div>
                    <div style="font-size: 28px; font-weight: 800; color: #0f172a; margin-top: 4px;">{format_inr(budget_amt)}</div>
                    <div style="font-size: 13px; color: #475569; margin-top: 6px;">
                        Spent in this period ({p_label}): <strong>{format_inr(spent_amt)}</strong>
                        {f"<span style='color: #64748b; font-size: 12px; margin-left: 8px;'> (All-time spent: {format_inr(all_time_spent)})</span>" if b_info.get('budget_type') != 'total' else ""}
                    </div>
                    <div style="background-color: #e2e8f0; border-radius: 6px; height: 10px; width: 100%; overflow: hidden; margin: 14px 0 6px 0;">
                        <div style="background-color: {'#e53e3e' if spent_amt > budget_amt else '#0d9488'}; width: {util_pct}%; height: 100%; border-radius: 6px;"></div>
                    </div>
                    <div style="display: flex; justify-content: space-between; font-size: 13px; color: #64748b;">
                        <span>{util_pct:.0f}% used</span>
                        <span style="font-weight: 600; color: {'#e53e3e' if rem_amt < 0 else '#0d9488'};">
                            {format_inr(rem_amt) + ' remaining' if rem_amt >= 0 else 'Over budget by ' + format_inr(-rem_amt)}
                        </span>
                    </div>
                """)
            else:
                render_html(f"""
                    <div style="padding: 10px 0;">
                        <div style="font-size: 16px; font-weight: 700; color: #0f172a; margin-bottom: 4px;">No target budget configured</div>
                        <div style="font-size: 13px; color: #64748b;">Set a target budget (Total, Monthly, or Yearly) below to track group expenditures against limits.</div>
                        <div style="font-size: 13px; color: #475569; margin-top: 8px;">Total spent in this group so far: <strong>{format_inr(spent_amt)}</strong></div>
                    </div>
                """)

        with st.form("update_grp_budget_form"):
            st.markdown("### Update Budget")
            c_up_b, c_up_t = st.columns([3, 2])
            with c_up_b:
                current_b_val = float(curr_grp.get('budget', 0) / 100.0) if curr_grp.get('budget') else 0.0
                new_b_in = st.number_input("Budget (INR, 0 to Remove)", value=current_b_val, min_value=0.0, step=1000.0, format="%.2f")
            with c_up_t:
                cur_budget = curr_grp.get('budget', 0)
                cur_type = curr_grp.get('budget_type') or 'total'
                type_opts = ["No Budget", "Monthly", "Yearly", "Total (All Time)"]
                if cur_budget <= 0:
                    def_idx = 0
                elif cur_type == 'monthly':
                    def_idx = 1
                elif cur_type == 'yearly':
                    def_idx = 2
                else:
                    def_idx = 3
                new_b_type_str = st.selectbox("Budget Period", type_opts, index=def_idx)

            c_sub1, c_sub2 = st.columns([2, 1.2])
            with c_sub1:
                sub_b = st.form_submit_button("Save Budget", type="primary", use_container_width=True)
            with c_sub2:
                sub_rem = st.form_submit_button("Remove Budget", type="secondary", use_container_width=True)

            if sub_rem:
                ok, msg = logic.set_group_budget(selected_gid, 0, "total")
                if ok:
                    st.success("Budget removed.")
                    st.rerun()
                else:
                    st.error(msg)
            elif sub_b:
                if new_b_type_str == "No Budget" or new_b_in <= 0:
                    ok, msg = logic.set_group_budget(selected_gid, 0, "total")
                else:
                    b_paise = int((Decimal(str(new_b_in)) * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))
                    selected_type = "monthly" if "Monthly" in new_b_type_str else ("yearly" if "Yearly" in new_b_type_str else "total")
                    ok, msg = logic.set_group_budget(selected_gid, b_paise, selected_type)
                if ok:
                    st.success("Budget updated.")
                    st.rerun()
                else:
                    st.error(msg)

    # TAB 4: MEMBERS
    with gtab4:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT u.id, u.name, u.email FROM users u JOIN members m ON m.user_id = u.id WHERE m.group_id = ?", (selected_gid,))
        m_rows = c.fetchall()
        conn.close()

        st.markdown("### Group Members")
        for mem in m_rows:
            init = "".join([p[0].upper() for p in mem['name'].split()[:2]])
            with st.container(border=True):
                c_m_l, c_m_r = st.columns([5, 1.2])
                with c_m_l:
                    render_html(f"""
                        <div style="display: flex; align-items: center; gap: 12px;">
                            <span style="width: 34px; height: 34px; border-radius: 50%; background-color: #1e293b; color: white; display: inline-flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 700;">{init}</span>
                            <div>
                                <div style="font-size: 14px; font-weight: 700; color: #0f172a;">{mem['name']} {' (You)' if mem['id'] == uid else ''}</div>
                                <div style="font-size: 12px; color: #64748b;">{mem['email']}</div>
                            </div>
                        </div>
                    """)
                if mem['id'] != uid:
                    with c_m_r:
                        if st.button("Remove", key=f"btn_remove_mem_{mem['id']}_{selected_gid}", use_container_width=True):
                            ok, msg = logic.remove_member_from_group(selected_gid, mem['id'])
                            if ok:
                                st.success(msg)
                                st.rerun()
                            else:
                                st.error(msg)

        st.markdown("### Add Member")
        eligible_tab_users = logic.get_eligible_users_for_group(selected_gid)
        if eligible_tab_users:
            st.markdown("**Option 1: Choose from registered users**")
            c_tsel, c_tadd = st.columns([4, 1.5])
            with c_tsel:
                chosen_tab_cand = st.selectbox(
                    "Registered User",
                    options=eligible_tab_users,
                    format_func=lambda u: f"{u['name']} ({u['email']})",
                    key="tab_cand_sel",
                    label_visibility="collapsed"
                )
            with c_tadd:
                if st.button("Add to Group", key="tab_add_cand_btn", type="primary", use_container_width=True):
                    ok, msg = logic.add_member_to_group(
                        group_id=selected_gid,
                        email=chosen_tab_cand['email'],
                        name=chosen_tab_cand['name'],
                        added_by_name=current_user['name']
                    )
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
            render_html("<div style='margin: 12px 0 8px 0; border-top: 1px dashed #cbd5e1;'></div>")

        st.markdown("**Option 2: Add by Name & Email**")
        with st.form("add_member_detail_form"):
            c_m_nm, c_m_em = st.columns(2)
            with c_m_nm:
                new_mem_n = st.text_input("Full Name", placeholder="e.g. Rahul Sharma")
            with c_m_em:
                new_mem_e = st.text_input("Email Address *", placeholder="e.g. rahul@example.com")
            c_m_ph, c_m_btn = st.columns([2.5, 1.5])
            with c_m_ph:
                new_mem_p = st.text_input("Phone Number (optional)", placeholder="e.g. 9876543210")
            with c_m_btn:
                render_html("<div style='height: 28px;'></div>")
                sub_m = st.form_submit_button("Add Member", type="primary", use_container_width=True)
            if sub_m:
                if not new_mem_e.strip():
                    st.error("Email address is required.")
                else:
                    ok, msg = logic.add_member_to_group(
                        group_id=selected_gid,
                        email=new_mem_e.strip(),
                        name=new_mem_n.strip(),
                        phone=new_mem_p.strip(),
                        added_by_name=current_user['name']
                    )
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)


# =========================================================================
# PAGE 7: ADD EXPENSE  (Smarter Bill Adding)
# =========================================================================
elif st.session_state.current_view == "add_expense":
    render_html("""
        <div style="margin-bottom: 20px;">
            <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">Add an Expense</h1>
            <div style="font-size: 14px; color: #64748b; margin-top: 4px;">Split the cost among group members.</div>
        </div>
    """)

    if not user_groups:
        st.warning("Please create or join a group first.")
        st.stop()

    # --- Smart category keyword map ---
    CATEGORY_KEYWORDS = {
        "Food":          ["dinner", "lunch", "breakfast", "pizza", "burger", "domino", "swiggy", "zomato",
                          "restaurant", "cafe", "coffee", "biryani", "food", "meal", "snack", "tea"],
        "Travel":        ["uber", "ola", "cab", "taxi", "train", "flight", "bus", "metro", "toll",
                          "petrol", "diesel", "fuel", "travel", "trip", "hotel", "stay", "booking"],
        "Groceries":     ["grocery", "vegetables", "milk", "dmart", "bigbasket", "blinkit", "zepto",
                          "fruits", "bread", "eggs", "supermarket"],
        "Entertainment": ["netflix", "amazon", "hotstar", "movie", "cinema", "concert", "ticket",
                          "game", "spotify", "subscription", "ott"],
        "Shopping":      ["amazon", "flipkart", "myntra", "clothes", "shoes", "shopping", "mall",
                          "electronics", "mobile", "laptop"],
        "Utilities":     ["electricity", "water", "wifi", "internet", "broadband", "gas", "recharge",
                          "phone bill", "jio", "airtel", "bsnl"],
        "Rent":          ["rent", "maintenance", "society", "housing", "flat", "pg", "hostel"],
        "Medical":       ["medicine", "doctor", "hospital", "pharmacy", "apollo", "clinic", "health"],
    }

    def smart_detect_category(name: str) -> str:
        name_lower = name.lower()
        for cat, keywords in CATEGORY_KEYWORDS.items():
            if any(kw in name_lower for kw in keywords):
                return cat
        return "Other"

    # Session state for smart fields
    if "smart_exp_name" not in st.session_state:
        st.session_state.smart_exp_name = ""
    if "smart_exp_amt" not in st.session_state:
        st.session_state.smart_exp_amt = 0.0
    if "smart_cat_override" not in st.session_state:
        st.session_state.smart_cat_override = None
    if "add_expense_mode" not in st.session_state:
        st.session_state.add_expense_mode = "Standard"
    if "bill_items" not in st.session_state:
        st.session_state.bill_items = []
    if "bill_tax_amt" not in st.session_state:
        st.session_state.bill_tax_amt = 0.0
    if "bill_uploaded_name" not in st.session_state:
        st.session_state.bill_uploaded_name = None

    default_idx = 0
    if st.session_state.selected_group_id:
        for idx, g in enumerate(user_groups):
            if g['id'] == st.session_state.selected_group_id:
                default_idx = idx
                break

    # Mode Selector: Standard vs Scan & Itemize Bill
    c_m1, c_m2 = st.columns([1, 1])
    with c_m1:
        if st.button("Standard Split (Lump Sum)", key="btn_mode_standard", 
                     type="primary" if st.session_state.add_expense_mode == "Standard" else "secondary",
                     use_container_width=True):
            st.session_state.add_expense_mode = "Standard"
            st.rerun()
    with c_m2:
        if st.button("Scan & Itemize Bill (Shared By Item)", key="btn_mode_scan",
                     type="primary" if st.session_state.add_expense_mode == "Scan" else "secondary",
                     use_container_width=True):
            st.session_state.add_expense_mode = "Scan"
            st.rerun()

    render_html("<div style='height: 10px;'></div>")

    # =========================================================================
    # MODE 1: STANDARD SPLIT
    # =========================================================================
    if st.session_state.add_expense_mode == "Standard":
        with st.container(border=True):
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                exp_name = st.text_input("Expense Name", placeholder="e.g. Dinner at Domino's, Uber to airport",
                                         value=st.session_state.smart_exp_name, key="exp_name_input")
                selected_grp = st.selectbox("Group", options=user_groups, index=default_idx,
                                            format_func=lambda x: x['name'], key="std_selected_grp")
            with col_f2:
                exp_amt = st.number_input("Amount (INR)", min_value=0.01, step=100.0, format="%.2f",
                                          value=float(st.session_state.smart_exp_amt) if st.session_state.smart_exp_amt > 0 else 0.01,
                                          key="std_exp_amt_input")

                # Auto-detect category from expense name
                auto_cat = smart_detect_category(exp_name) if exp_name.strip() else "Other"
                if st.session_state.smart_cat_override is not None:
                    detected_cat_idx = CATEGORIES.index(st.session_state.smart_cat_override) if st.session_state.smart_cat_override in CATEGORIES else 0
                else:
                    detected_cat_idx = CATEGORIES.index(auto_cat) if auto_cat in CATEGORIES else 0

                if exp_name.strip() and auto_cat != "Other" and st.session_state.smart_cat_override is None:
                    render_html(f"<div style='font-size: 11.5px; color: #0d9488; margin-bottom: 4px; font-weight: 600;'>✓ Auto-detected: {auto_cat}</div>")

                exp_cat = st.selectbox("Category", CATEGORIES, index=detected_cat_idx, key="exp_cat_select")
                # Track manual overrides
                if exp_cat != auto_cat:
                    st.session_state.smart_cat_override = exp_cat
                else:
                    st.session_state.smart_cat_override = None

            # Fetch members in selected group
            gid = selected_grp['id']
            conn = database.get_connection()
            c = conn.cursor()
            c.execute("SELECT u.id, u.name, u.email FROM users u JOIN members m ON m.user_id = u.id WHERE m.group_id = ?", (gid,))
            group_members = [dict(r) for r in c.fetchall()]
            conn.close()

            # Paid By and Included Members row
            c_pb, c_inc = st.columns(2)
            with c_pb:
                payer_default_idx = 0
                for idx, m in enumerate(group_members):
                    if m['id'] == uid:
                        payer_default_idx = idx
                        break
                paid_by_user = st.selectbox("Paid By", options=group_members, index=payer_default_idx, format_func=lambda x: x['name'], key="exp_paid_by")
            with c_inc:
                included_members = st.multiselect(
                    "Split Between (uncheck to exclude members)",
                    options=group_members,
                    default=group_members,
                    format_func=lambda x: x['name'],
                    key="exp_included_members"
                )

            render_html("<div style='font-size: 13px; font-weight: 700; color: #475569; margin: 16px 0 8px 0;'>Split Method</div>")
            split_method = st.radio("Method", ["Equally", "Unequally", "By Percentage"], horizontal=True, label_visibility="collapsed")

            # Split calculation based on included members
            total_paise = int((Decimal(str(exp_amt)) * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))
            active_members = included_members if included_members else []
            member_ids = [m['id'] for m in active_members]
            custom_inputs = {}

            if not active_members:
                st.error("Please select at least one member to split the expense with.")
                preview_shares = []
                is_val = False
                err = "At least one member must be included."
            else:
                if split_method != "Equally":
                    st.write("Enter values per member:")
                    cols_m = st.columns(min(len(active_members), 3))
                    for idx, m in enumerate(active_members):
                        with cols_m[idx % 3]:
                            val = st.text_input(f"{m['name']}", value="0.00", key=f"cust_{m['id']}")
                            custom_inputs[m['id']] = val

                method_mapping = {"Equally": "Equally", "Unequally": "Unequally by amount", "By Percentage": "By percentage"}
                is_val, err, preview_shares = logic.calculate_split_shares(
                    total_paise=total_paise,
                    selected_member_ids=member_ids,
                    method=method_mapping[split_method],
                    custom_inputs=custom_inputs
                )

            # Live Split Preview
            render_html("<div style='font-size: 13px; font-weight: 700; color: #475569; margin: 16px 0 8px 0;'>Split Preview</div>")
            if is_val and exp_amt > 0 and preview_shares:
                mem_lookup = {m['id']: m['name'] for m in group_members}
                chips_html = "<div style='display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 8px;'>"
                for mid, sh in preview_shares:
                    name = mem_lookup.get(mid, f"User {mid}")
                    initials = "".join([p[0].upper() for p in name.split()[:2]])
                    amount_str = format_inr(sh)
                    chips_html += f"""
                        <div style="display: flex; align-items: center; gap: 8px; background: #f0fdfa;
                                    border: 1px solid #99f6e4; border-radius: 10px; padding: 8px 14px;">
                            <span style="width: 28px; height: 28px; border-radius: 50%; background: #0d9488;
                                         color: white; font-size: 11px; font-weight: 800;
                                         display: inline-flex; align-items: center; justify-content: center;">{initials}</span>
                            <div>
                                <div style="font-size: 12px; font-weight: 700; color: #0f172a;">{name}</div>
                                <div style="font-size: 13px; font-weight: 800; color: #0d9488;">{amount_str}</div>
                            </div>
                        </div>"""
                chips_html += "</div>"
                render_html(chips_html)
            elif exp_amt <= 0:
                render_html("<div style='font-size: 13px; color: #94a3b8; font-style: italic;'>Enter an amount above to see the split preview.</div>")
            elif not is_val and active_members:
                st.warning(err)

            col_sp, c_c1, c_c2 = st.columns([3.5, 1.5, 1.8])
            with c_c1:
                if st.button("Cancel", use_container_width=True, key="cancel_std_exp"):
                    st.session_state.smart_exp_name = ""
                    st.session_state.smart_exp_amt = 0.0
                    st.session_state.smart_cat_override = None
                    st.session_state.current_view = "dashboard"
                    st.rerun()
            with c_c2:
                if st.button("Save Expense", type="primary", use_container_width=True, key="save_std_exp"):
                    if not exp_name.strip():
                        st.error("Expense name is required.")
                    elif exp_amt <= 0:
                        st.error("Amount must be greater than zero.")
                    elif not active_members:
                        st.error("At least one member must be included in the split.")
                    elif not is_val:
                        st.error(err)
                    else:
                        ok, msg = logic.record_expense(
                            group_id=gid,
                            title=exp_name.strip(),
                            amount_paise=total_paise,
                            paid_by_id=paid_by_user['id'],
                            category=exp_cat,
                            notes="",
                            date_str=datetime.date.today().strftime("%Y-%m-%d"),
                            splits=preview_shares
                        )
                        if ok:
                            st.success("Expense saved.")
                            st.session_state.smart_exp_name = ""
                            st.session_state.smart_exp_amt = 0.0
                            st.session_state.smart_cat_override = None
                            st.session_state.selected_group_id = gid
                            st.session_state.current_view = "group_details"
                            st.rerun()
                        else:
                            st.error(msg)

    # =========================================================================
    # MODE 2: SCAN & ITEMIZE BILL (SHARED BY ITEM)
    # =========================================================================
    else:
        with st.container(border=True):
            col_b1, col_b2 = st.columns(2)
            with col_b1:
                bill_title = st.text_input("Expense / Bill Name", 
                                           placeholder="e.g. DMart Groceries, Domino's, Pharmacy",
                                           value=st.session_state.smart_exp_name or "Receipt Expense",
                                           key="scan_bill_name")
                selected_grp = st.selectbox("Group", options=user_groups, index=default_idx,
                                            format_func=lambda x: x['name'], key="scan_selected_grp")
            with col_b2:
                # Auto-detect category
                b_cat = smart_detect_category(bill_title) if bill_title.strip() else "Other"
                b_cat_idx = CATEGORIES.index(b_cat) if b_cat in CATEGORIES else 0
                bill_cat = st.selectbox("Category", CATEGORIES, index=b_cat_idx, key="scan_cat_select")

            # Fetch members in selected group
            gid = selected_grp['id']
            conn = database.get_connection()
            c = conn.cursor()
            c.execute("SELECT u.id, u.name, u.email FROM users u JOIN members m ON m.user_id = u.id WHERE m.group_id = ?", (gid,))
            group_members = [dict(r) for r in c.fetchall()]
            conn.close()

            # Paid By dropdown
            payer_def_idx = 0
            for idx, m in enumerate(group_members):
                if m['id'] == uid:
                    payer_def_idx = idx
                    break
            bill_paid_by = st.selectbox("Paid By", options=group_members, index=payer_def_idx,
                                        format_func=lambda x: x['name'], key="scan_paid_by")

            # Receipt upload area
            render_html("<div style='font-size: 13px; font-weight: 700; color: #475569; margin: 16px 0 8px 0;'>Upload Receipt Photo / Document</div>")
            c_up1, c_up2 = st.columns([3.5, 1.2])
            with c_up1:
                uploaded_bill = st.file_uploader("Upload bill image or PDF", type=["png", "jpg", "jpeg", "pdf"], key="scan_file_uploader", label_visibility="collapsed")
            with c_up2:
                rescan_trigger = st.button("↻ Re-scan Receipt", key="btn_rescan_receipt", use_container_width=True, help="Re-extract items and tax from the uploaded receipt")
            
            PARSER_VER = 4
            force_rescan = rescan_trigger or (uploaded_bill and st.session_state.get("_bill_parser_ver") != PARSER_VER)
            
            if uploaded_bill and (st.session_state.bill_uploaded_name != uploaded_bill.name or force_rescan):
                st.session_state.bill_uploaded_name = uploaded_bill.name
                st.session_state._bill_parser_ver = PARSER_VER
                parsed_items = []
                extracted_tax = 0.0
                raw_text = ""

                # 1. If PDF document
                if uploaded_bill.name.lower().endswith(".pdf"):
                    try:
                        import pypdf
                        reader = pypdf.PdfReader(uploaded_bill)
                        raw_text = "\n".join(p.extract_text() or "" for p in reader.pages)
                    except Exception:
                        pass
                else:
                    # 2. If Image: Call OCR Engine 2 (specialized for receipts & columnar tables)
                    try:
                        import base64, urllib.request, urllib.parse, json
                        file_bytes = uploaded_bill.getvalue()
                        b64_img = base64.b64encode(file_bytes).decode('utf-8')
                        mime = f"image/{uploaded_bill.name.rsplit('.', 1)[-1].lower()}"
                        if mime == "image/jpg":
                            mime = "image/jpeg"
                        
                        # Use an optional key supplied by the developer environment.
                        api_key = os.environ.get('OCR_SPACE_API_KEY', '').strip()
                        api_keys = [api_key] if api_key else []
                        for a_key in api_keys:
                            try:
                                data = urllib.parse.urlencode({
                                    'apikey': a_key,
                                    'language': 'eng',
                                    'isTable': 'false',
                                    'OCREngine': '2',
                                    'base64Image': f"data:{mime};base64,{b64_img}"
                                }).encode('utf-8')

                                req = urllib.request.Request(
                                    'https://api.ocr.space/parse/image',
                                    data=data,
                                    headers={'User-Agent': 'Mozilla/5.0'}
                                )
                                with urllib.request.urlopen(req, timeout=18) as resp:
                                    res = json.loads(resp.read().decode('utf-8'))
                                    if res.get('ParsedResults'):
                                        raw_text = "\n".join(r.get('ParsedText', '') for r in res['ParsedResults'])
                                        if raw_text.strip():
                                            break
                            except Exception:
                                continue
                    except Exception:
                        pass

                # Parse receipt text using columnar receipt parser
                if raw_text:
                    import re
                    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

                    # Header tokens to ignore/strip
                    HEADER_TOKENS = ['item', 'items', 'qty', 'quantity', 'price', 'amount', 'rate', 'particulars', 'desc', 'description']

                    def clean_item_title(raw_title):
                        if not raw_title:
                            return 'Item'
                        pat = r'^(?:' + '|'.join(HEADER_TOKENS) + r')\b[\s\:\-\/]*'
                        cleaned = raw_title.strip()
                        while re.search(pat, cleaned, flags=re.IGNORECASE):
                            cleaned = re.sub(pat, '', cleaned, flags=re.IGNORECASE).strip()
                        end_pat = r'[\s\:\-\/]+(?:' + '|'.join(HEADER_TOKENS) + r')$'
                        while re.search(end_pat, cleaned, flags=re.IGNORECASE):
                            cleaned = re.sub(end_pat, '', cleaned, flags=re.IGNORECASE).strip()
                        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
                        return cleaned if cleaned else 'Item'

                    # Locate table start (skip all header lines like Item, Qty, Price, Amount)
                    start_idx = 0
                    for idx, l in enumerate(lines):
                        words = [w.lower() for w in re.findall(r'[A-Za-z]+', l)]
                        if words and all(w in HEADER_TOKENS for w in words):
                            start_idx = idx + 1
                        elif start_idx > 0:
                            break

                    # Locate end of item rows (before Totals, GST, Summary, Tax)
                    end_idx = len(lines)
                    for idx in range(start_idx, len(lines)):
                        lower = lines[idx].lower()
                        if any(k in lower for k in ['items:', 'subtotal', 'total gst', 'net total', 'payable', 'tax summary', 'orders:']):
                            end_idx = idx
                            break

                    content_lines = lines[start_idx:end_idx]

                    def is_price_or_qty(s):
                        cleaned = s.replace(',', '').strip()
                        return bool(re.match(r'^(?:\d+\s+)?\d+(?:\.\d{1,2})?$', cleaned))

                    def extract_final_price(s):
                        parts = re.findall(r'\d+(?:\.\d{1,2})?', s)
                        return float(parts[-1]) if parts else 0.0

                    curr_name_parts = []
                    i = 0
                    while i < len(content_lines):
                        line = content_lines[i]
                        cleaned_l = clean_item_title(line)
                        if not cleaned_l or cleaned_l.lower() in HEADER_TOKENS:
                            i += 1
                            continue

                        # Check if line has both item name and price together
                        inline_m = re.match(r'^([A-Za-z0-9\s&/\-\.]{3,35})\s+(?:\d+\s+)?(?:INR|Rs\.?|₹)?\s*(\d+(?:\.\d{1,2})?)$', line, re.IGNORECASE)
                        if inline_m:
                            in_name = clean_item_title(inline_m.group(1))
                            if in_name and in_name.lower() not in HEADER_TOKENS:
                                parsed_items.append({'name': in_name, 'price': float(inline_m.group(2))})
                            curr_name_parts = []
                            i += 1
                            continue

                        if is_price_or_qty(line):
                            final_price = extract_final_price(line)
                            # If next line is also a price line (like '1 290.00' followed by '290.00')
                            if i + 1 < len(content_lines) and is_price_or_qty(content_lines[i + 1]):
                                next_price = extract_final_price(content_lines[i + 1])
                                if next_price > 0:
                                    final_price = next_price
                                    i += 1

                            if curr_name_parts and final_price > 0:
                                item_name = clean_item_title(' '.join(curr_name_parts))
                                if item_name and item_name.lower() not in HEADER_TOKENS:
                                    parsed_items.append({'name': item_name, 'price': final_price})
                                curr_name_parts = []
                        else:
                            curr_name_parts.append(line)
                        i += 1

                    # Extract Total GST (priority to Total GST amount, else sum of CGST+SGST)
                    for idx in range(end_idx, len(lines)):
                        l = lines[idx]
                        if 'total gst' in l.lower() or 'gst' in l.lower():
                            # Remove percentage notations like (5%) or 2.5% so they aren't parsed as the currency amount
                            cleaned_line = re.sub(r'\d+(?:\.\d+)?\s*%', '', l).strip()
                            m = re.findall(r'(\d+\.\d{1,2})', cleaned_line)
                            if m:
                                extracted_tax = float(m[-1])
                                break
                            elif idx + 1 < len(lines):
                                next_cleaned = re.sub(r'\d+(?:\.\d+)?\s*%', '', lines[idx + 1]).strip()
                                m2 = re.findall(r'(\d+\.\d{1,2})', next_cleaned)
                                if m2:
                                    extracted_tax = float(m2[0])
                                    break

                    if extracted_tax == 0.0:
                        cgst_sgst = 0.0
                        for idx in range(end_idx, len(lines)):
                            l = lines[idx]
                            if re.search(r'\b[CS]\s*GST\b', l, re.IGNORECASE):
                                cleaned_l = re.sub(r'\d+(?:\.\d+)?\s*%', '', l).strip()
                                nums = re.findall(r'(\d+\.\d{1,2})', cleaned_l)
                                if nums:
                                    cgst_sgst += float(nums[-1])
                        if cgst_sgst > 0:
                            extracted_tax = cgst_sgst

                    # Fallback: Net Total - Subtotal
                    if extracted_tax == 0.0 and parsed_items:
                        items_sub = sum(it['price'] for it in parsed_items)
                        for idx in range(end_idx, len(lines)):
                            l = lines[idx].lower()
                            if any(k in l for k in ['net total', 'grand total', 'payable amt', 'bill total', 'total amount']):
                                cleaned = re.sub(r'[^\d\.]', '', lines[idx])
                                m = re.findall(r'\d+(?:\.\d{1,2})?', cleaned)
                                val = float(m[-1]) if m else 0.0
                                if not val and idx + 1 < len(lines):
                                    m2 = re.findall(r'\d+(?:\.\d{1,2})?', lines[idx+1])
                                    val = float(m2[0]) if m2 else 0.0
                                if val > items_sub:
                                    extracted_tax = round(val - items_sub, 2)
                                    break

                if not parsed_items:
                    st.warning("Could not read text clearly from this image. Please try a clearer photo or add items below.")
                else:
                    st.session_state.bill_items = parsed_items
                    st.session_state.bill_tax_amt = float(extracted_tax)
                    st.session_state.scan_tax_widget = float(extracted_tax)
                    st.session_state._tax_synced_file = uploaded_bill.name
                    st.session_state.smart_exp_name = f"Bill: {uploaded_bill.name.rsplit('.', 1)[0].replace('_', ' ').capitalize()}"
                    st.rerun()

            # Only show line items section when a bill has been uploaded and items exist
            if st.session_state.bill_items:
                # Helper function for cleaning item names in existing session state
                import re
                HEADER_TOKENS_SAN = ['item', 'items', 'qty', 'quantity', 'price', 'amount', 'rate', 'particulars', 'desc', 'description']
                def sanitize_title(t):
                    if not t: return "Item"
                    pat = r'^(?:' + '|'.join(HEADER_TOKENS_SAN) + r')\b[\s\:\-\/]*'
                    c = t.strip()
                    while re.search(pat, c, flags=re.IGNORECASE):
                        c = re.sub(pat, '', c, flags=re.IGNORECASE).strip()
                    end_pat = r'[\s\:\-\/]+(?:' + '|'.join(HEADER_TOKENS_SAN) + r')$'
                    while re.search(end_pat, c, flags=re.IGNORECASE):
                        c = re.sub(end_pat, '', c, flags=re.IGNORECASE).strip()
                    c = re.sub(r'\s+', ' ', c).strip()
                    return c if c else "Item"

                render_html("<hr style='margin: 16px 0; border: none; border-top: 1px solid #e2e8f0;'>")
                render_html("""
                    <div style="margin-bottom: 14px;">
                        <div style="font-size: 15px; font-weight: 700; color: #0f172a; letter-spacing: -0.2px;">Itemized Bill Breakdown</div>
                        <div style="font-size: 12.5px; color: #64748b; margin-top: 2px;">Allocate each item to the members who shared it. Taxes and fees are distributed proportionally.</div>
                    </div>
                """)

                # Table Header
                th_c1, th_c2, th_c3, th_c4 = st.columns([3, 1.6, 4.4, 0.8])
                with th_c1:
                    render_html("<div style='font-size: 11px; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.5px;'>Item Description</div>")
                with th_c2:
                    render_html("<div style='font-size: 11px; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.5px;'>Amount (₹)</div>")
                with th_c3:
                    render_html("<div style='font-size: 11px; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.5px;'>Allocated Members</div>")
                with th_c4:
                    render_html("<div></div>")

                # Dynamic Item Rows
                item_data_updated = []
                item_shares = {m['id']: Decimal(0) for m in group_members}
                subtotal = Decimal(0)

                for i, itm in enumerate(st.session_state.bill_items):
                    raw_n = sanitize_title(itm.get("name", f"Item {i+1}"))
                    r_c1, r_c2, r_c3, r_c4 = st.columns([3, 1.6, 4.4, 0.8])
                    with r_c1:
                        new_n = st.text_input(f"Item #{i+1}", value=raw_n, key=f"bi_name_{i}", label_visibility="collapsed")
                    with r_c2:
                        new_p = st.number_input(f"Price #{i+1}", min_value=0.0, step=50.0, format="%.2f", 
                                                value=float(itm.get("price", 0.0)), key=f"bi_price_{i}", label_visibility="collapsed")
                    with r_c3:
                        # Multi-select for who this item is Shared By
                        def_shared = itm.get("shared_by") if itm.get("shared_by") is not None else group_members
                        shared_by = st.multiselect(
                            f"Shared By #{i+1}",
                            options=group_members,
                            default=def_shared,
                            format_func=lambda x: x['name'],
                            key=f"bi_shared_{i}",
                            label_visibility="collapsed"
                        )
                    with r_c4:
                        if st.button("✕", key=f"bi_del_{i}", help="Delete item"):
                            st.session_state.bill_items.pop(i)
                            st.rerun()

                    item_data_updated.append({"name": new_n, "price": new_p, "shared_by": shared_by})
                    p_dec = Decimal(str(new_p))
                    subtotal += p_dec
                    if shared_by:
                        per_head = p_dec / Decimal(len(shared_by))
                        for m in shared_by:
                            item_shares[m['id']] += per_head

                st.session_state.bill_items = item_data_updated

                # Add Item Button
                if st.button("+ Add Another Line Item", key="scan_add_item_btn"):
                    st.session_state.bill_items.append({"name": f"Item {len(st.session_state.bill_items)+1}", "price": 0.0, "shared_by": group_members})
                    st.rerun()

                # Shared Tax / Delivery / Service Charge row
                render_html("<div style='height: 10px;'></div>")
                tx_c1, tx_c2 = st.columns([2, 2])
                with tx_c1:
                    # In Streamlit, if an input has a key, passing both value and key causes it to ignore value if key exists.
                    # We ensure st.session_state['scan_tax_widget'] always equals st.session_state.bill_tax_amt.
                    if "scan_tax_widget" not in st.session_state or st.session_state.get("_tax_synced_file") != st.session_state.bill_uploaded_name:
                        st.session_state.scan_tax_widget = float(st.session_state.bill_tax_amt)
                        st.session_state._tax_synced_file = st.session_state.bill_uploaded_name

                    tax_amt = st.number_input(
                        "Taxes / Packaging / Delivery Fees (Split Proportionally)",
                        min_value=0.0,
                        step=10.0,
                        format="%.2f",
                        key="scan_tax_widget",
                        help="Taxes are split proportionally based on the items each person consumed."
                    )
                    st.session_state.bill_tax_amt = float(tax_amt)
                with tx_c2:
                    total_bill_val = float(subtotal) + float(tax_amt)
                    render_html(f"""
                        <div style="padding: 14px 18px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; margin-top: 14px;">
                            <span style="font-size: 12px; font-weight: 700; color: #64748b; text-transform: uppercase;">Total Bill Amount</span>
                            <div style="font-size: 20px; font-weight: 800; color: #0d9488;">{format_inr(int(total_bill_val * 100))}</div>
                        </div>
                    """)

                # Add proportional taxes to shares
                tax_dec = Decimal(str(tax_amt))
                final_shares = {}
                member_tax_shares = {}
                for m in group_members:
                    mid = m['id']
                    m_sub = item_shares[mid]
                    if subtotal > 0 and tax_dec > 0:
                        prop_tax = (m_sub / subtotal) * tax_dec
                    else:
                        prop_tax = Decimal(0)
                    member_tax_shares[mid] = prop_tax
                    final_shares[mid] = m_sub + prop_tax

                # Live Split Preview Chips for Itemized
                render_html("<div style='font-size: 13px; font-weight: 700; color: #475569; margin: 20px 0 8px 0;'>Itemized Split Summary</div>")
                chips_html = "<div style='display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px;'>"
                mem_lookup = {m['id']: m['name'] for m in group_members}
                total_allocated = Decimal(0)

                for mid, sh in final_shares.items():
                    if sh > 0:
                        name = mem_lookup.get(mid, f"User {mid}")
                        initials = "".join([p[0].upper() for p in name.split()[:2]])
                        sh_paise = int((sh * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))
                        amount_str = format_inr(sh_paise)
                        item_part = format_inr(int((item_shares[mid] * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP)))
                        tax_part = format_inr(int((member_tax_shares[mid] * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP)))
                        total_allocated += sh
                        chips_html += f"""
                            <div style="display: flex; align-items: center; gap: 10px; background: #f0fdfa;
                                        border: 1px solid #99f6e4; border-radius: 10px; padding: 10px 14px; min-width: 170px;">
                                <span style="width: 32px; height: 32px; border-radius: 50%; background: #0d9488;
                                             color: white; font-size: 11px; font-weight: 800;
                                             display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;">{initials}</span>
                                <div>
                                    <div style="font-size: 12px; font-weight: 700; color: #0f172a;">{name}</div>
                                    <div style="font-size: 14px; font-weight: 800; color: #0d9488;">{amount_str}</div>
                                    <div style="font-size: 10.5px; color: #64748b; margin-top: 1px;">{item_part} items + {tax_part} tax</div>
                                </div>
                            </div>"""
                chips_html += "</div>"
                render_html(chips_html)

                # Expandable detailed audit table for tax split
                if subtotal > 0 and tax_dec > 0:
                    with st.expander("View Detailed Proportional Tax Breakdown", expanded=False):
                        table_rows_html = ""
                        for mid, sh in final_shares.items():
                            if sh > 0:
                                name = mem_lookup.get(mid, f"User {mid}")
                                m_sub = item_shares[mid]
                                m_tax = member_tax_shares[mid]
                                pct = (m_sub / subtotal) * Decimal(100) if subtotal > 0 else Decimal(0)
                                table_rows_html += f"""
                                    <tr style="border-bottom: 1px solid #f1f5f9;">
                                        <td style="padding: 8px 12px; font-weight: 600; color: #1e293b;">{name}</td>
                                        <td style="padding: 8px 12px; color: #475569;">{format_inr(int(m_sub * 100))}</td>
                                        <td style="padding: 8px 12px; color: #64748b;">{pct:.1f}%</td>
                                        <td style="padding: 8px 12px; color: #0d9488; font-weight: 600;">{format_inr(int(m_tax * 100))}</td>
                                        <td style="padding: 8px 12px; font-weight: 700; color: #0f172a;">{format_inr(int(sh * 100))}</td>
                                    </tr>
                                """
                        # Total summary row
                        tot_sub_str = format_inr(int(subtotal * 100))
                        tot_tax_str = format_inr(int(tax_dec * 100))
                        tot_bill_str = format_inr(int((subtotal + tax_dec) * 100))
                        table_rows_html += f"""
                            <tr style="background: #f8fafc; font-weight: 700;">
                                <td style="padding: 9px 12px; color: #0f172a;">Total</td>
                                <td style="padding: 9px 12px; color: #0f172a;">{tot_sub_str}</td>
                                <td style="padding: 9px 12px; color: #64748b;">100.0%</td>
                                <td style="padding: 9px 12px; color: #0d9488;">{tot_tax_str}</td>
                                <td style="padding: 9px 12px; color: #0d9488;">{tot_bill_str}</td>
                            </tr>
                        """
                        render_html(f"""
                            <div style="border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; margin: 4px 0 10px 0;">
                                <table style="width: 100%; border-collapse: collapse; font-size: 12px; text-align: left;">
                                    <thead>
                                        <tr style="background: #f8fafc; border-bottom: 1px solid #e2e8f0; color: #64748b; font-weight: 700;">
                                            <th style="padding: 8px 12px;">MEMBER</th>
                                            <th style="padding: 8px 12px;">ITEMS ATE</th>
                                            <th style="padding: 8px 12px;">SHARE OF FOOD</th>
                                            <th style="padding: 8px 12px;">TAX SHARE</th>
                                            <th style="padding: 8px 12px;">TOTAL PAYABLE</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {table_rows_html}
                                    </tbody>
                                </table>
                            </div>
                            <div style="font-size: 11px; color: #64748b; margin-top: 4px;">
                                Proportional formula: <code>Member Tax Share = (Member Items ÷ Subtotal) × Total Tax</code>.
                            </div>
                        """)

                # Action Buttons
                col_bsp, c_bc1, c_bc2 = st.columns([3.5, 1.5, 1.8])
                with c_bc1:
                    if st.button("Cancel", use_container_width=True, key="cancel_scan_exp"):
                        st.session_state.smart_exp_name = ""
                        st.session_state.smart_exp_amt = 0.0
                        st.session_state.bill_items = []
                        st.session_state.bill_tax_amt = 0.0
                        st.session_state.bill_uploaded_name = None
                        st.session_state.current_view = "dashboard"
                        st.rerun()
                with c_bc2:
                    if st.button("Save Itemized Expense", type="primary", use_container_width=True, key="save_scan_exp"):
                        if not bill_title.strip():
                            st.error("Expense / Bill name is required.")
                        elif total_bill_val <= 0:
                            st.error("Total bill amount must be greater than zero.")
                        else:
                            tot_paise = int((Decimal(str(total_bill_val)) * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))
                            splits_list = []
                            for mid, sh in final_shares.items():
                                s_paise = int((sh * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))
                                if s_paise > 0:
                                    splits_list.append((mid, s_paise))

                            ok, msg = logic.record_expense(
                                group_id=gid,
                                title=bill_title.strip(),
                                amount_paise=tot_paise,
                                paid_by_id=bill_paid_by['id'],
                                category=bill_cat,
                                notes=f"Itemized bill ({len(st.session_state.bill_items)} items)",
                                date_str=datetime.date.today().strftime("%Y-%m-%d"),
                                splits=splits_list
                            )
                            if ok:
                                st.success("Itemized expense saved successfully.")
                                st.session_state.smart_exp_name = ""
                                st.session_state.smart_exp_amt = 0.0
                                st.session_state.bill_items = []
                                st.session_state.bill_tax_amt = 0.0
                                st.session_state.bill_uploaded_name = None
                                st.session_state.selected_group_id = gid
                                st.session_state.current_view = "group_details"
                                st.rerun()
                            else:
                                st.error(msg)
            else:
                render_html("""
                    <div style="margin-top: 24px; padding: 24px; text-align: center; background-color: #f8fafc; border: 2px dashed #cbd5e1; border-radius: 10px;">
                        <div style="font-size: 14px; font-weight: 700; color: #475569;">No bill uploaded yet</div>
                        <div style="font-size: 13px; color: #94a3b8; margin-top: 4px;">Upload your bill photo above to automatically extract all items and prices.</div>
                    </div>
                """)


# =========================================================================
# PAGE 8: SETTLE UP
# =========================================================================
elif st.session_state.current_view == "settle_up":
    render_html("""
        <div style="margin-bottom: 20px;">
            <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">Settle Up</h1>
        </div>
    """)

    if not user_groups:
        st.info("No groups available.")
        st.stop()

    # Session state for pre-filled debt
    if "active_settle_debt" not in st.session_state:
        st.session_state.active_settle_debt = None

    default_idx = 0
    if st.session_state.selected_group_id:
        for idx, g in enumerate(user_groups):
            if g['id'] == st.session_state.selected_group_id:
                default_idx = idx
                break

    chosen_grp = st.selectbox("Select Group", options=user_groups, index=default_idx, format_func=lambda x: x['name'])
    gid = chosen_grp['id']

    # Fetch group members
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT u.id, u.name FROM users u JOIN members m ON m.user_id = u.id WHERE m.group_id = ?", (gid,))
    m_list = [dict(r) for r in c.fetchall()]
    conn.close()

    # Section 1: WHO OWES WHOM
    render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin: 16px 0 10px 0;'>WHO OWES WHOM</div>")
    debts = logic.calculate_simplified_debts(gid)

    if not debts:
        with st.container(border=True):
            st.success("Everyone in this group is settled up.")
    else:
        for idx, debt in enumerate(debts):
            with st.container(border=True):
                is_creditor = (debt['creditor_id'] == uid)
                if is_creditor:
                    c_d_l, c_d_s, c_d_r = st.columns([4, 1.2, 1.4])
                else:
                    c_d_l, c_d_s = st.columns([5, 1])

                with c_d_l:
                    render_html(f"""
                        <div style="font-size: 15px; font-weight: 700; color: #0f172a; padding-top: 6px;">
                            {debt['debtor_name']} owes {debt['creditor_name']} {format_inr(debt['amount'])}
                        </div>
                    """)
                with c_d_s:
                    if st.button("Settle", key=f"quick_settle_btn_{idx}", use_container_width=True):
                        st.session_state.active_settle_debt = debt
                        st.rerun()
                if is_creditor:
                    with c_d_r:
                        if st.button("Remind", key=f"quick_remind_btn_{idx}", use_container_width=True):
                            ok, msg, _ = logic.send_and_record_reminder(gid, debt['debtor_id'], uid, debt['amount'])
                            if ok:
                                st.success(f"Payment reminder sent to {debt['debtor_name']}!")
                                st.rerun()
                            else:
                                st.error(msg)

    # Section 2: Record a Payment — pre-filled from Settle button click
    render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin: 24px 0 10px 0;'>Record a Payment</div>")

    # Determine pre-fill values from active_settle_debt
    prefill = st.session_state.active_settle_debt
    prefill_from_id = prefill['debtor_id'] if prefill else None
    prefill_to_id   = prefill['creditor_id'] if prefill else None
    prefill_amount  = prefill['amount'] / 100.0 if prefill else 0.01

    # Find default indices for selectboxes
    from_idx = next((i for i, m in enumerate(m_list) if m['id'] == prefill_from_id), 0)
    to_idx   = next((i for i, m in enumerate(m_list) if m['id'] == prefill_to_id), 0)

    with st.container(border=True):
        c_p1, c_p2, c_p3 = st.columns(3)
        with c_p1:
            p_from = st.selectbox("From", options=m_list, index=from_idx,
                                  format_func=lambda x: x['name'], key="pay_from")
        with c_p2:
            p_to = st.selectbox("To", options=m_list, index=to_idx,
                                format_func=lambda x: x['name'], key="pay_to")
        with c_p3:
            st.text_input("Group", value=chosen_grp['name'], disabled=True)

        p_amount_val = float(prefill_amount)
        if prefill:
            pay_opt = st.radio(
                "Payment Option",
                ["Pay Full Amount", "Pay Partial Amount"],
                horizontal=True,
                key="settle_pay_option"
            )
            if pay_opt == "Pay Partial Amount":
                p_amount = st.number_input(
                    "Amount (enter partial amount to pay)",
                    min_value=0.01,
                    max_value=float(prefill_amount),
                    step=50.0,
                    format="%.2f",
                    value=min(float(prefill_amount), 500.0) if float(prefill_amount) > 500.0 else float(prefill_amount) / 2.0
                )
            else:
                p_amount = st.number_input(
                    "Amount (Full)",
                    min_value=0.01,
                    step=100.0,
                    format="%.2f",
                    value=p_amount_val,
                    disabled=True
                )
        else:
            p_amount = st.number_input("Amount", min_value=0.01, step=100.0, format="%.2f", value=p_amount_val)

        col_sp, c_b1, c_b2 = st.columns([3.5, 1.5, 2.0])
        with c_b1:
            if st.button("Cancel", key="cancel_settle", use_container_width=True):
                st.session_state.active_settle_debt = None
                st.session_state.current_view = "dashboard"
                st.rerun()
        with c_b2:
            if st.button("Record Payment", type="primary", use_container_width=True):
                if p_from['id'] == p_to['id']:
                    st.error("Payer and recipient cannot be the same person.")
                elif p_amount <= 0:
                    st.error("Amount must be greater than zero.")
                else:
                    paid_paise = int((Decimal(str(p_amount)) * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))
                    logic.record_settlement(
                        group_id=gid,
                        payer_id=p_from['id'],
                        payee_id=p_to['id'],
                        amount_paise=paid_paise,
                        date_str=datetime.date.today().strftime("%Y-%m-%d"),
                        payer_name=p_from['name'],
                        payee_name=p_to['name']
                    )
                    st.success("Payment recorded.")
                    st.session_state.active_settle_debt = None
                    st.session_state.current_view = "dashboard"
                    st.rerun()


# =========================================================================
# PAGE 9: ALL EXPENSES
# =========================================================================
elif st.session_state.current_view == "all_expenses":
    render_html("""
        <div style="margin-bottom: 20px;">
            <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">All Expenses</h1>
        </div>
    """)

    # Filter Bar matching Page 9
    c_f1, c_f2, c_f3, c_f4 = st.columns([3, 3, 3, 1.4])
    with c_f1:
        grp_opts = [{"id": 0, "name": "All Groups"}] + user_groups
        f_grp = st.selectbox("Group", options=grp_opts, format_func=lambda x: x['name'])
    with c_f2:
        cat_opts = ["All"] + CATEGORIES
        f_cat = st.selectbox("Category", options=cat_opts)
    with c_f3:
        f_date = st.selectbox("Date", options=["All Dates", "Last 7 Days", "This Month", "Last 30 Days"])
    with c_f4:
        st.write("")
        st.write("")
        if st.button("Reset", use_container_width=True):
            st.rerun()

    # Query all expenses across groups
    conn = database.get_connection()
    c = conn.cursor()
    query = """
        SELECT e.title, u.name as payer_name, e.category, e.date, e.amount, g.name as group_name
        FROM expenses e
        JOIN groups_data g ON g.id = e.group_id
        JOIN members m ON m.group_id = e.group_id
        JOIN users u ON u.id = e.paid_by
        WHERE m.user_id = ?
    """
    params = [uid]

    if f_grp['id'] != 0:
        query += " AND e.group_id = ?"
        params.append(f_grp['id'])
    if f_cat != "All":
        query += " AND e.category = ?"
        params.append(f_cat)

    query += " ORDER BY e.date DESC, e.id DESC"
    c.execute(query, tuple(params))
    rows = c.fetchall()
    conn.close()

    if not rows:
        st.info("No matching expenses found.")
    else:
        table_data = [
            {
                "Expense": r['title'],
                "Paid By": r['payer_name'],
                "Group": r['group_name'],
                "Category": r['category'] or 'General',
                "Date": r['date'],
                "Amount": format_inr(r['amount'])
            }
            for r in rows
        ]
        st.table(pd.DataFrame(table_data))


# =========================================================================
# PAGE 10: RECENT ACTIVITY
# =========================================================================
elif st.session_state.current_view == "recent_activity":
    render_html("""
        <div style="margin-bottom: 20px;">
            <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">Recent Activity</h1>
        </div>
    """)

    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT a.description, g.name as group_name, a.created
        FROM activity a
        JOIN groups_data g ON g.id = a.group_id
        JOIN members m ON m.group_id = g.id
        WHERE m.user_id = ?
        ORDER BY a.id DESC
    """, (uid,))
    activities = c.fetchall()
    conn.close()

    if not activities:
        st.info("No recent activity.")
    else:
        for act in activities:
            with st.container(border=True):
                render_html(f"""
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <span style="width: 10px; height: 10px; border-radius: 50%; background-color: #0d9488; flex-shrink: 0;"></span>
                        <div>
                            <div style="font-size: 14.5px; font-weight: 600; color: #0f172a;">{act['description']}</div>
                            <div style="font-size: 12px; color: #64748b; margin-top: 2px;">{act['group_name']} &bull; {act['created']}</div>
                        </div>
                    </div>
                """)


# =========================================================================
# PAGE 11: SPENDING INSIGHTS
# =========================================================================
elif st.session_state.current_view == "insights":
    render_html("""
        <div style="margin-bottom: 20px;">
            <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">Spending Insights</h1>
        </div>
    """)

    today = datetime.date.today()
    first_this_month = today.replace(day=1).strftime("%Y-%m-%d")
    first_this_week = (today - datetime.timedelta(days=today.weekday())).strftime("%Y-%m-%d")

    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT 
            COALESCE(SUM(amount), 0) as all_time,
            COALESCE(SUM(CASE WHEN date >= ? THEN amount ELSE 0 END), 0) as monthly,
            COALESCE(SUM(CASE WHEN date >= ? THEN amount ELSE 0 END), 0) as weekly
        FROM expenses
        WHERE group_id IN (SELECT group_id FROM members WHERE user_id = ?)
    """, (first_this_month, first_this_week, uid))
    metrics = c.fetchone()
    all_time = metrics['all_time']
    monthly = metrics['monthly']
    weekly = metrics['weekly']

    # 3 Top KPI Cards matching Page 11
    m1, m2, m3 = st.columns(3)
    with m1:
        render_html(f"""
            <div class="kpi-metric-box">
                <div class="kpi-metric-title">All-Time Spending</div>
                <div class="kpi-metric-num" style="color: #0f172a;">{format_inr(all_time)}</div>
            </div>
        """)
    with m2:
        render_html(f"""
            <div class="kpi-metric-box">
                <div class="kpi-metric-title">This Month</div>
                <div class="kpi-metric-num" style="color: #0d9488;">{format_inr(monthly)}</div>
            </div>
        """)
    with m3:
        render_html(f"""
            <div class="kpi-metric-box">
                <div class="kpi-metric-title">This Week</div>
                <div class="kpi-metric-num" style="color: #0f172a;">{format_inr(weekly)}</div>
            </div>
        """)

    render_html("<div style='height: 16px;'></div>")

    # Middle Row: Category Breakdown & Six-Month Trend
    col_pie, col_bar = st.columns(2)
    with col_pie:
        render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin-bottom: 8px;'>Category Breakdown</div>")
        c.execute("""
            SELECT category, SUM(amount) as total_cat
            FROM expenses
            WHERE group_id IN (SELECT group_id FROM members WHERE user_id = ?)
            GROUP BY category
            ORDER BY total_cat DESC
        """, (uid,))
        cat_rows = c.fetchall()

        if cat_rows:
            cat_df = pd.DataFrame([
                {"Category": r['category'] or 'Other', "Amount": r['total_cat'] / 100.0}
                for r in cat_rows
            ])
            palette = ["#0d9488", "#f59e0b", "#3b82f6", "#ec4899", "#8b5cf6"]
            fig_p = px.pie(cat_df, values="Amount", names="Category", hole=0.6, color_discrete_sequence=palette)
            fig_p.update_layout(margin=dict(t=10, b=10, l=10, r=10), showlegend=True, height=260)
            st.plotly_chart(fig_p, use_container_width=True)

    with col_bar:
        render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin-bottom: 8px;'>Six-Month Trend</div>")
        months_data = []
        curr_m = today.replace(day=1)
        for i in range(5, -1, -1):
            y = curr_m.year
            m_idx = curr_m.month - i
            while m_idx <= 0:
                m_idx += 12
                y -= 1
            st_d = datetime.date(y, m_idx, 1)
            nxt_m = m_idx + 1
            nxt_y = y
            if nxt_m > 12:
                nxt_m = 1
                nxt_y += 1
            end_d = datetime.date(nxt_y, nxt_m, 1)

            c.execute("""
                SELECT COALESCE(SUM(amount), 0) FROM expenses
                WHERE date >= ? AND date < ? AND group_id IN (SELECT group_id FROM members WHERE user_id = ?)
            """, (st_d.strftime("%Y-%m-%d"), end_d.strftime("%Y-%m-%d"), uid))
            m_amt = c.fetchone()[0]
            months_data.append({"Month": st_d.strftime("%b"), "Spending": m_amt / 100.0})

        m_trend_df = pd.DataFrame(months_data)
        fig_b = px.bar(m_trend_df, x="Month", y="Spending", color_discrete_sequence=["#0d9488"])
        fig_b.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=260, yaxis_title="INR", xaxis_title="")
        st.plotly_chart(fig_b, use_container_width=True)

    # Bottom Row: Who Paid What
    render_html("<div style='font-size: 13px; font-weight: 800; color: #475569; margin: 16px 0 8px 0;'>Who Paid What</div>")
    c.execute("""
        SELECT u.name, SUM(e.amount) as total_paid
        FROM expenses e
        JOIN users u ON u.id = e.paid_by
        WHERE e.group_id IN (SELECT group_id FROM members WHERE user_id = ?)
        GROUP BY e.paid_by
        ORDER BY total_paid DESC
    """, (uid,))
    payers = c.fetchall()
    conn.close()

    if payers:
        p_df = pd.DataFrame([
            {"Member": r['name'], "Amount Paid": r['total_paid'] / 100.0}
            for r in payers
        ])
        fig_wpw = px.bar(p_df, x="Amount Paid", y="Member", orientation="h", color_discrete_sequence=["#0d9488"])
        fig_wpw.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=220, xaxis_title="INR", yaxis_title="")
        st.plotly_chart(fig_wpw, use_container_width=True)


# =========================================================================
# PAGE 12: ACCOUNT SETTINGS
# =========================================================================
elif st.session_state.current_view == "account":
    render_html("""
        <div style="margin-bottom: 20px;">
            <h1 style="font-size: 26px; font-weight: 800; color: #0f172a; margin: 0;">Account Settings</h1>
        </div>
    """)

    with st.container(border=True):
        with st.form("account_form"):
            new_name = st.text_input("Full Name", value=current_user['name'])
            new_email = st.text_input("Email", value=current_user['email'])
            new_phone = st.text_input("Phone Number", value=current_user.get('phone') or "9876543210")
            sub_acc = st.form_submit_button("Update Account", type="primary", use_container_width=True)

            if sub_acc:
                conn = database.get_connection()
                with conn:
                    cur = conn.cursor()
                    cur.execute("UPDATE users SET name = ?, email = ?, phone = ? WHERE id = ?",
                                (new_name.strip(), new_email.strip(), new_phone.strip(), uid))
                conn.close()
                st.session_state.user = auth.get_user_by_id(uid)
                st.success("Account updated.")
                st.rerun()


