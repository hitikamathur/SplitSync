def get_app_css() -> str:
    return """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800;900&display=swap');

        /* Global Typography & Colors */
        html, body, [class*="css"], .stApp {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
            background-color: #f8fafc !important;
            color: #0f172a !important;
        }

        /* Top Green Brand Bar */
        .ss-global-topbar {
            background-color: #0d9488;
            color: #ffffff;
            height: 56px;
            padding: 0 24px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            width: 100%;
            box-sizing: border-box;
            position: sticky;
            top: 0;
            z-index: 999;
        }
        .ss-topbar-brand {
            display: flex;
            align-items: center;
            gap: 10px;
            font-size: 20px;
            font-weight: 800;
            letter-spacing: -0.5px;
            color: #ffffff;
        }
        .ss-topbar-user {
            display: flex;
            align-items: center;
            gap: 12px;
            font-size: 14px;
            font-weight: 600;
            color: #ffffff;
        }
        .ss-user-badge {
            background-color: #99f6e4;
            color: #134e4a;
            font-size: 12px;
            font-weight: 800;
            padding: 4px 8px;
            border-radius: 9999px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 26px;
            height: 26px;
        }

        /* Hide Streamlit Default Chrome while keeping sidebar toggle available */
        #MainMenu {display: none !important;}
        footer {display: none !important;}
        
        header[data-testid="stHeader"] {
            background: transparent !important;
            height: 0px !important;
            min-height: 0px !important;
            border: none !important;
            z-index: 10001 !important;
            overflow: visible !important;
            pointer-events: none !important;
        }
        header[data-testid="stHeader"] > * {
            pointer-events: auto !important;
        }
        
        /* Keep stToolbar active so stExpandSidebarButton is rendered, but hide actions & decorations */
        [data-testid="stToolbar"] {
            background: transparent !important;
            overflow: visible !important;
            height: 0px !important;
            min-height: 0px !important;
        }
        [data-testid="stToolbarActions"],
        [data-testid="stToolbar"] [data-testid="stBaseButton-headerNoPadding"]:not([data-testid="stExpandSidebarButton"]),
        [data-testid="stToolbar"] button:not([data-testid="stExpandSidebarButton"]):not([aria-label*="sidebar" i]):not([aria-label*="Sidebar" i]),
        [data-testid="stMainMenu"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"],
        #stConnectionStatus {
            display: none !important;
        }
        
        /* Make sidebar collapse button in the sidebar always visible */
        [data-testid="stSidebarCollapseButton"] {
            opacity: 1 !important;
            visibility: visible !important;
            display: flex !important;
        }
        [data-testid="stSidebarCollapseButton"] button {
            color: #0d9488 !important;
        }

        /* Ensure sidebar re-open / expand toggle button is ALWAYS visible when collapsed */
        [data-testid="stExpandSidebarButton"],
        button[aria-label="Expand sidebar"],
        button[aria-label*="Expand sidebar" i],
        [data-testid="collapsedControl"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            z-index: 10005 !important;
            pointer-events: auto !important;
            background-color: #ffffff !important;
            color: #0d9488 !important;
            border: 1px solid #cbd5e1 !important;
            border-radius: 8px !important;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15) !important;
            top: 10px !important;
            left: 10px !important;
            position: fixed !important;
            width: 36px !important;
            height: 36px !important;
            padding: 4px !important;
            align-items: center !important;
            justify-content: center !important;
            cursor: pointer !important;
        }
        [data-testid="stExpandSidebarButton"] svg,
        button[aria-label="Expand sidebar"] svg,
        [data-testid="collapsedControl"] svg {
            fill: #0d9488 !important;
            color: #0d9488 !important;
        }

        /* Main Content Container */
        .main .block-container {
            max-width: 1280px !important;
            padding-top: 1rem !important;
            padding-bottom: 3rem !important;
            padding-left: 1.5rem !important;
            padding-right: 1.5rem !important;
        }

        /* Landing Page Specifics */
        .landing-hero-title {
            font-size: 54px;
            font-weight: 800;
            color: #0f172a;
            line-height: 1.15;
            letter-spacing: -1.5px;
            margin-bottom: 16px;
        }
        .landing-hero-sub {
            font-size: 18px;
            color: #64748b;
            line-height: 1.6;
            max-width: 440px;
        }
        .landing-card-box {
            background-color: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 32px;
            box-shadow: 0 4px 20px -2px rgba(0, 0, 0, 0.05);
        }

        /* KPI Cards on Dashboard & Insights */
        .kpi-metric-box {
            background-color: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            padding: 16px 20px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            box-shadow: 0 1px 3px rgba(0,0,0,0.02);
            height: 100%;
        }
        .kpi-metric-title {
            font-size: 12px;
            font-weight: 700;
            color: #64748b;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 4px;
        }
        .kpi-metric-num {
            font-size: 26px;
            font-weight: 800;
            letter-spacing: -0.5px;
        }

        /* Sidebar Customizations */
        section[data-testid="stSidebar"] {
            background-color: #ffffff !important;
            border-right: 1px solid #e2e8f0 !important;
            padding-top: 1rem !important;
        }
        section[data-testid="stSidebar"] div.stButton > button {
            text-align: left !important;
            justify-content: flex-start !important;
            border: none !important;
            background-color: transparent !important;
            color: #334155 !important;
            font-size: 14px !important;
            font-weight: 600 !important;
            padding: 8px 12px !important;
            border-radius: 6px !important;
            box-shadow: none !important;
            width: 100% !important;
            white-space: nowrap !important;
            overflow: visible !important;
            text-overflow: unset !important;
        }
        section[data-testid="stSidebar"] div.stButton > button:hover {
            background-color: #f1f5f9 !important;
            color: #0f172a !important;
        }

        /* Sidebar Section Titles */
        .sidebar-section-heading {
            font-size: 11px;
            font-weight: 800;
            color: #94a3b8;
            letter-spacing: 1px;
            text-transform: uppercase;
            margin-top: 24px;
            margin-bottom: 8px;
            padding-left: 12px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        /* Modern Unified Containers */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 10px !important;
            border: 1px solid #e2e8f0 !important;
            background-color: #ffffff !important;
            padding: 16px 20px !important;
            margin-bottom: 14px !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.02) !important;
        }

        /* Buttons Hierarchy */
        div.stButton > button {
            border-radius: 6px;
            font-weight: 600;
            font-size: 13.5px;
            padding: 0.5rem 1rem;
            border: 1px solid #cbd5e1;
            background-color: #ffffff;
            color: #0f172a;
            transition: all 0.15s ease-in-out;
            white-space: nowrap !important;
            overflow: visible !important;
            text-overflow: unset !important;
        }
        div.stButton > button:hover {
            background-color: #f8fafc;
            border-color: #94a3b8;
        }
        div.stButton > button[kind="primary"] {
            background-color: #0d9488 !important;
            border-color: #0d9488 !important;
            color: #ffffff !important;
        }
        div.stButton > button[kind="primary"]:hover {
            background-color: #0f766e !important;
            border-color: #0f766e !important;
        }

        /* Top Bar Container */
        .st-key-ss_global_topbar_container {
            background-color: #0d9488 !important;
            border-radius: 12px !important;
            padding: 8px 16px !important;
            margin-bottom: 4px !important;
            box-shadow: 0 4px 14px rgba(13, 148, 136, 0.22) !important;
            border: none !important;
        }
        /* Avatar circle button in topbar */
        .st-key-ss_global_topbar_container .st-key-topbar_avatar_btn button {
            background-color: #ffffff !important;
            color: #0d9488 !important;
            border: none !important;
            border-radius: 50% !important;
            width: 40px !important;
            height: 40px !important;
            min-height: 40px !important;
            padding: 0 !important;
            font-size: 13px !important;
            font-weight: 800 !important;
            letter-spacing: 0px !important;
            box-shadow: 0 2px 8px rgba(0,0,0,0.18) !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            cursor: pointer !important;
            float: right !important;
        }
        .st-key-ss_global_topbar_container .st-key-topbar_avatar_btn button:hover {
            background-color: #f0fdfa !important;
            box-shadow: 0 4px 12px rgba(0,0,0,0.22) !important;
        }

        /* User Dropdown Panel */
        .st-key-ss_user_dropdown_panel {
            position: fixed !important;
            top: 68px !important;
            right: 20px !important;
            z-index: 10010 !important;
            background-color: #ffffff !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 12px !important;
            padding: 16px !important;
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.14) !important;
            min-width: 240px !important;
            max-width: 280px !important;
        }
        .ss-dropdown-info {
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 14px;
            padding-bottom: 14px;
            border-bottom: 1px solid #f1f5f9;
        }
        .ss-dropdown-avatar {
            width: 42px;
            height: 42px;
            border-radius: 50%;
            background-color: #0d9488;
            color: #ffffff;
            font-size: 14px;
            font-weight: 800;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .ss-dropdown-name {
            font-size: 14px;
            font-weight: 700;
            color: #0f172a;
        }
        .ss-dropdown-email {
            font-size: 12px;
            color: #64748b;
            margin-top: 2px;
        }

        /* Orange Accent Button */
        .orange-btn button {
            background-color: #ea580c !important;
            border-color: #ea580c !important;
            color: #ffffff !important;
        }
        .orange-btn button:hover {
            background-color: #c2410c !important;
            border-color: #c2410c !important;
        }

        /* Red Settle Button */
        [class*="st-key-settle_btn_wrap_"] div.stButton > button,
        [class*="st-key-settle_debt_btn_"] div.stButton > button {
            background-color: #dc2626 !important;
            border-color: #dc2626 !important;
            color: #ffffff !important;
            font-weight: 700 !important;
        }
        [class*="st-key-settle_btn_wrap_"] div.stButton > button:hover,
        [class*="st-key-settle_debt_btn_"] div.stButton > button:hover {
            background-color: #b91c1c !important;
            border-color: #b91c1c !important;
        }

        /* Badges */
        .badge-positive {
            display: inline-block;
            background-color: #f0fdfa;
            color: #0d9488 !important;
            border: 1px solid #99f6e4;
            padding: 4px 10px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: 700;
        }
        .badge-negative {
            display: inline-block;
            background-color: #fef2f2;
            color: #dc2626 !important;
            border: 1px solid #fecaca;
            padding: 4px 10px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: 700;
        }
        .badge-neutral {
            display: inline-block;
            background-color: #f1f5f9;
            color: #475569 !important;
            border: 1px solid #e2e8f0;
            padding: 4px 10px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: 700;
        }

        /* Avatar circles */
        .avatar-circle {
            width: 34px;
            height: 34px;
            border-radius: 50%;
            background-color: #1e293b;
            color: #ffffff;
            font-size: 12px;
            font-weight: 700;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }

        /* Modern Table Overrides */
        div[data-testid="stTable"] {
            border-radius: 8px;
            overflow: hidden;
            border: 1px solid #e2e8f0;
        }
    </style>
    """

def get_landing_css() -> str:
    return get_app_css()

def get_dashboard_css() -> str:
    return get_app_css()

def get_custom_css() -> str:
    return get_app_css()

