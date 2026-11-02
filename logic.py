import math
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Any, Tuple, Optional
from database import get_connection

CATEGORIES = [
    "Food",
    "Travel",
    "Shopping",
    "Rent",
    "Groceries",
    "Entertainment",
    "Utilities",
    "Medical",
    "Other"
]

def format_inr(paise: int) -> str:
    """Format paise as INR string (e.g. 150050 -> '₹1,500.50')."""
    rupees = Decimal(paise) / Decimal(100)
    # Split integer and decimal parts
    is_neg = rupees < 0
    abs_rupees = abs(rupees)
    int_part = int(abs_rupees)
    dec_part = f"{abs_rupees:.2f}".split(".")[1]
    
    # Format Indian numbering system: last 3 digits, then groups of 2
    s = str(int_part)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted_int = ",".join(groups) + "," + last3
    else:
        formatted_int = s
    
    res = f"₹{formatted_int}.{dec_part}"
    return f"-{res}" if is_neg else res

def compact_money(paise: int) -> str:
    """Compact money representation matching Android implementation."""
    if paise >= 10_000_000:
        val = Decimal(paise) / Decimal(10_000_000)
        return f"₹{val.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}L"
    if paise >= 100_000:
        val = Decimal(paise) / Decimal(100_000)
        return f"₹{val.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}k"
    return format_inr(paise)

def get_user_net_balance(user_id: int, group_id: Optional[int] = None) -> int:
    """
    Calculate net balance for a user in paise.
    Positive: user is owed money
    Negative: user owes money
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        group_filter = "" if group_id is None else f" AND group_id = {int(group_id)}"
        group_filter_expense = "" if group_id is None else f" AND e.group_id = {int(group_id)}"

        # 1. Total paid by user in expenses
        cursor.execute(f"SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE paid_by = ?{group_filter}", (user_id,))
        paid = cursor.fetchone()[0]

        # 2. Total share of user in splits
        cursor.execute(
            f"SELECT COALESCE(SUM(s.share), 0) FROM splits s JOIN expenses e ON e.id = s.expense_id WHERE s.user_id = ?{group_filter_expense}",
            (user_id,)
        )
        share = cursor.fetchone()[0]

        # 3. Total settlements paid out by user (as payer)
        cursor.execute(f"SELECT COALESCE(SUM(amount), 0) FROM settlements WHERE payer = ?{group_filter}", (user_id,))
        settled_out = cursor.fetchone()[0]

        # 4. Total settlements received by user (as payee)
        cursor.execute(f"SELECT COALESCE(SUM(amount), 0) FROM settlements WHERE payee = ?{group_filter}", (user_id,))
        settled_in = cursor.fetchone()[0]

        return paid - share + settled_out - settled_in
    finally:
        conn.close()

def get_pairwise_balance(user_id_1: int, user_id_2: int, group_id: int) -> int:
    """
    Calculate direct pairwise balance between user_id_1 and user_id_2 in a group.
    Returns:
    > 0: user_id_2 owes user_id_1 (user_id_1 is owed money)
    < 0: user_id_1 owes user_id_2 (user_id_1 owes money)
    == 0: settled up
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        # What user_id_2 owes user_id_1: expenses paid by user_id_1 where user_id_2 had a share
        cursor.execute("""
            SELECT COALESCE(SUM(s.share), 0)
            FROM splits s
            JOIN expenses e ON e.id = s.expense_id
            WHERE e.group_id = ? AND e.paid_by = ? AND s.user_id = ?
        """, (group_id, user_id_1, user_id_2))
        u2_share_of_u1 = cursor.fetchone()[0]

        # What user_id_1 owes user_id_2: expenses paid by user_id_2 where user_id_1 had a share
        cursor.execute("""
            SELECT COALESCE(SUM(s.share), 0)
            FROM splits s
            JOIN expenses e ON e.id = s.expense_id
            WHERE e.group_id = ? AND e.paid_by = ? AND s.user_id = ?
        """, (group_id, user_id_2, user_id_1))
        u1_share_of_u2 = cursor.fetchone()[0]

        # Settlements user_id_2 paid user_id_1
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM settlements WHERE group_id = ? AND payer = ? AND payee = ?",
            (group_id, user_id_2, user_id_1)
        )
        s_2_to_1 = cursor.fetchone()[0]

        # Settlements user_id_1 paid user_id_2
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM settlements WHERE group_id = ? AND payer = ? AND payee = ?",
            (group_id, user_id_1, user_id_2)
        )
        s_1_to_2 = cursor.fetchone()[0]

        return (u2_share_of_u1 - u1_share_of_u2) + s_1_to_2 - s_2_to_1
    finally:
        conn.close()

def get_group_balances(group_id: int) -> List[Dict[str, Any]]:
    """Get net balance for every member in a group."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.id, u.name, u.email
            FROM users u
            JOIN members m ON m.user_id = u.id
            WHERE m.group_id = ?
            ORDER BY u.name
        """, (group_id,))
        members = cursor.fetchall()
        
        results = []
        for mem in members:
            uid = mem['id']
            # paid
            cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE group_id = ? AND paid_by = ?", (group_id, uid))
            paid = cursor.fetchone()[0]
            # share
            cursor.execute("""
                SELECT COALESCE(SUM(s.share), 0)
                FROM splits s
                JOIN expenses e ON e.id = s.expense_id
                WHERE e.group_id = ? AND s.user_id = ?
            """, (group_id, uid))
            share = cursor.fetchone()[0]
            # settlements paid
            cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM settlements WHERE group_id = ? AND payer = ?", (group_id, uid))
            settled_out = cursor.fetchone()[0]
            # settlements received
            cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM settlements WHERE group_id = ? AND payee = ?", (group_id, uid))
            settled_in = cursor.fetchone()[0]

            net = paid - share + settled_out - settled_in
            results.append({
                "id": uid,
                "name": mem['name'],
                "email": mem['email'],
                "net": net
            })
        return results
    finally:
        conn.close()

def calculate_simplified_debts(group_id: int) -> List[Dict[str, Any]]:
    """
    Greedy debt simplification bipartite algorithm matching debtors and creditors.
    Matches exact logic in MainActivity.java renderGroupDebts / settlementSuggestions.
    """
    members = get_group_balances(group_id)
    debtors = []
    creditors = []
    
    for m in members:
        if m['net'] < 0:
            debtors.append({
                "id": m['id'],
                "name": m['name'],
                "amount": -m['net']
            })
        elif m['net'] > 0:
            creditors.append({
                "id": m['id'],
                "name": m['name'],
                "amount": m['net']
            })
            
    debts = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        debtor = debtors[i]
        creditor = creditors[j]
        amount = min(debtor['amount'], creditor['amount'])
        
        debts.append({
            "debtor_id": debtor['id'],
            "debtor_name": debtor['name'],
            "creditor_id": creditor['id'],
            "creditor_name": creditor['name'],
            "amount": amount
        })
        
        debtor['amount'] -= amount
        creditor['amount'] -= amount
        
        if debtor['amount'] == 0:
            i += 1
        if creditor['amount'] == 0:
            j += 1
            
    return debts

def calculate_split_shares(
    total_paise: int,
    selected_member_ids: List[int],
    method: str,
    custom_inputs: Dict[int, str]
) -> Tuple[bool, str, List[Tuple[int, int]]]:
    """
    Calculate and validate individual shares based on method.
    Returns: (is_valid, error_message, [(user_id, share_paise)])
    """
    if total_paise <= 0:
        return False, "Total amount must be greater than zero.", []
    if not selected_member_ids:
        return False, "At least one member must be selected for the split.", []
        
    k = len(selected_member_ids)
    
    if method == "Equally":
        each = total_paise // k
        rem = total_paise % k
        shares = []
        for idx, uid in enumerate(selected_member_ids):
            share = each + (1 if idx < rem else 0)
            shares.append((uid, share))
        return True, "", shares

    elif method == "Unequally by amount":
        shares = []
        sum_paise = 0
        for uid in selected_member_ids:
            val_str = custom_inputs.get(uid, "0").strip()
            try:
                dec = Decimal(val_str)
                paise = int((dec * 100).to_integral_value(rounding=ROUND_HALF_UP))
                if paise < 0:
                    return False, "Individual shares cannot be negative.", []
                shares.append((uid, paise))
                sum_paise += paise
            except Exception:
                return False, f"Invalid amount entered for member ID {uid}.", []
                
        if sum_paise != total_paise:
            diff = abs(total_paise - sum_paise)
            if sum_paise > total_paise:
                return False, f"Sum of shares ({format_inr(sum_paise)}) exceeds total amount ({format_inr(total_paise)}) by {format_inr(diff)}.", []
            else:
                return False, f"Sum of shares ({format_inr(sum_paise)}) is less than total amount ({format_inr(total_paise)}) by {format_inr(diff)}.", []
        return True, "", shares

    elif method == "By percentage":
        total_pct = Decimal(0)
        raw_shares = []
        for uid in selected_member_ids:
            val_str = custom_inputs.get(uid, "0").strip()
            try:
                pct = Decimal(val_str)
                if pct < 0:
                    return False, "Percentages cannot be negative.", []
                total_pct += pct
                # share = round(total * pct / 100)
                share_paise = int((Decimal(total_paise) * pct / Decimal(100)).to_integral_value(rounding=ROUND_HALF_UP))
                raw_shares.append((uid, share_paise))
            except Exception:
                return False, f"Invalid percentage entered for member ID {uid}.", []

        if abs(total_pct - Decimal(100)) > Decimal("0.001"):
            return False, f"Percentages must sum to exactly 100%. Current sum: {total_pct}%.", []

        # Rounding reconciliation
        assigned = sum(s[1] for s in raw_shares)
        delta = total_paise - assigned
        
        # Adjust remainder from last share backwards
        reconciled = []
        for i in range(len(raw_shares) - 1, -1, -1):
            uid, s = raw_shares[i]
            if delta > 0:
                reconciled.insert(0, (uid, s + delta))
                delta = 0
            elif delta < 0:
                take = min(s, -delta)
                reconciled.insert(0, (uid, s - take))
                delta += take
            else:
                reconciled.insert(0, (uid, s))
                
        if delta != 0:
            return False, "Could not reconcile split rounding.", []
            
        return True, "", reconciled

    return False, "Unknown split method.", []

def record_expense(
    group_id: int,
    title: str,
    amount_paise: int,
    paid_by_id: int,
    category: str,
    notes: str,
    date_str: str,
    splits: List[Tuple[int, int]]
) -> Tuple[bool, str]:
    conn = get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO expenses (group_id, title, amount, paid_by, date, category, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (group_id, title.strip(), amount_paise, paid_by_id, date_str, category, notes.strip()))
            expense_id = cursor.lastrowid
            
            for uid, share in splits:
                cursor.execute("""
                    INSERT INTO splits (expense_id, user_id, share)
                    VALUES (?, ?, ?)
                """, (expense_id, uid, share))
                
            cursor.execute("""
                INSERT INTO activity (group_id, description)
                VALUES (?, ?)
            """, (group_id, f"Expense added: {title.strip()} ({format_inr(amount_paise)})"))
            
        return True, "Expense saved successfully."
    except Exception as e:
        return False, f"Failed to record expense: {e}"
    finally:
        conn.close()

def record_settlement(
    group_id: int,
    payer_id: int,
    payee_id: int,
    amount_paise: int,
    date_str: str,
    payer_name: str,
    payee_name: str
) -> Tuple[bool, str]:
    conn = get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO settlements (group_id, payer, payee, amount, date)
                VALUES (?, ?, ?, ?, ?)
            """, (group_id, payer_id, payee_id, amount_paise, date_str))
            
            cursor.execute("""
                INSERT INTO activity (group_id, description)
                VALUES (?, ?)
            """, (group_id, f"{payer_name} paid {format_inr(amount_paise)} to {payee_name}"))
            
        return True, "Settlement recorded successfully."
    except Exception as e:
        return False, f"Failed to record settlement: {e}"
    finally:
        conn.close()

def send_and_record_reminder(
    group_id: int,
    payer_id: int,
    payee_id: int,
    amount_paise: int,
    custom_note: Optional[str] = None
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Sends an automated email reminder to the debtor and records it on their SplitSync account.
    """
    from email_service import send_payment_reminder_email
    conn = get_connection()
    try:
        cursor = conn.cursor()
        # Fetch debtor details
        cursor.execute("SELECT name, email FROM users WHERE id = ?", (payer_id,))
        debtor = cursor.fetchone()
        if not debtor:
            return False, "Debtor user account not found.", {}

        # Fetch creditor details
        cursor.execute("SELECT name FROM users WHERE id = ?", (payee_id,))
        creditor = cursor.fetchone()
        creditor_name = creditor['name'] if creditor else "A group member"

        # Fetch group details
        cursor.execute("SELECT name FROM groups_data WHERE id = ?", (group_id,))
        grp = cursor.fetchone()
        group_name = grp['name'] if grp else "Group"

        # Format amount
        formatted_amount = format_inr(amount_paise)

        # Dispatch automated email
        email_result = send_payment_reminder_email(
            debtor_name=debtor['name'],
            debtor_email=debtor['email'],
            creditor_name=creditor_name,
            group_name=group_name,
            amount_formatted=formatted_amount,
            custom_note=custom_note
        )

        with conn:
            # Record reminder on their SplitSync account
            cursor.execute("""
                INSERT INTO reminders (group_id, payer, payee, amount, trigger_at, status, message)
                VALUES (?, ?, ?, ?, ?, 'pending', ?)
            """, (group_id, payer_id, payee_id, amount_paise, int(datetime.now().timestamp() * 1000), custom_note or ""))
            
            cursor.execute("""
                INSERT INTO activity (group_id, description)
                VALUES (?, ?)
            """, (group_id, f"Automated email reminder sent to {debtor['name']} ({debtor['email']}) to pay {formatted_amount} to {creditor_name}"))

        return True, f"Automated reminder email dispatched to {debtor['email']}.", email_result
    except Exception as e:
        return False, f"Failed to send reminder: {e}", {}
    finally:
        conn.close()

def get_user_incoming_reminders(user_id: int) -> List[Dict[str, Any]]:
    """Fetch active reminders received by this user (reminders to pay). Only shows reminders where both users are active members."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT r.id, r.amount, r.created, r.message, r.status,
                   g.name as group_name, g.id as group_id,
                   r.payer as debtor_id, r.payee as creditor_id,
                   u.name as creditor_name, u.email as creditor_email
            FROM reminders r
            JOIN groups_data g ON g.id = r.group_id
            JOIN users u ON u.id = r.payee
            JOIN members m_payer ON m_payer.group_id = r.group_id AND m_payer.user_id = r.payer
            JOIN members m_payee ON m_payee.group_id = r.group_id AND m_payee.user_id = r.payee
            WHERE r.payer = ? AND r.status = 'pending'
            ORDER BY r.id DESC
        """, (user_id,))
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()

def get_user_outgoing_reminders(user_id: int) -> List[Dict[str, Any]]:
    """Fetch reminders sent by this user to others. Only shows reminders where both users are active members."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT r.id, r.amount, r.created, r.message, r.status,
                   g.name as group_name, g.id as group_id,
                   u.name as debtor_name, u.email as debtor_email
            FROM reminders r
            JOIN groups_data g ON g.id = r.group_id
            JOIN users u ON u.id = r.payer
            JOIN members m_payer ON m_payer.group_id = r.group_id AND m_payer.user_id = r.payer
            JOIN members m_payee ON m_payee.group_id = r.group_id AND m_payee.user_id = r.payee
            WHERE r.payee = ?
            ORDER BY r.id DESC
        """, (user_id,))
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()

def resolve_reminder(reminder_id: int) -> Tuple[bool, str]:
    """Mark a reminder as resolved / cleared."""
    conn = get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE reminders SET status = 'resolved' WHERE id = ?", (reminder_id,))
        return True, "Reminder marked as resolved."
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()

def record_reminder(
    group_id: int,
    payer_id: int,
    payee_id: int,
    amount_paise: int,
    trigger_timestamp: int,
    payer_name: str
) -> Tuple[bool, str]:
    ok, msg, _ = send_and_record_reminder(group_id, payer_id, payee_id, amount_paise)
    return ok, msg

def get_eligible_users_for_group(group_id: int) -> List[Dict[str, Any]]:
    """Return registered users who are not currently members of the specified group."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.id, u.name, u.email, u.phone
            FROM users u
            WHERE u.id NOT IN (SELECT user_id FROM members WHERE group_id = ?)
            ORDER BY u.name
        """, (group_id,))
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()

def add_member_to_group(
    group_id: int,
    email: str,
    name: Optional[str] = None,
    phone: Optional[str] = None,
    added_by_name: Optional[str] = None
) -> Tuple[bool, str]:
    """Add an existing user or create a new user and add them as a member to the group."""
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email or "." not in clean_email:
        return False, "Please enter a valid email address."

    conn = get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            # 1. Check if user already exists
            cursor.execute("SELECT id, name, email FROM users WHERE email = ?", (clean_email,))
            existing_user = cursor.fetchone()

            if existing_user:
                target_uid = existing_user['id']
                target_name = existing_user['name']
            else:
                # Create user with placeholder credentials
                target_name = (name or "").strip() or clean_email.split("@")[0].title()
                clean_phone = (phone or "").strip() or "0000000000"
                import os, base64
                from auth import derive_key
                salt = os.urandom(16)
                salt_b64 = base64.b64encode(salt).decode('utf-8')
                hash_b64 = derive_key("welcome123", salt)
                cursor.execute(
                    "INSERT INTO users (name, email, phone, salt, hash) VALUES (?, ?, ?, ?, ?)",
                    (target_name, clean_email, clean_phone, salt_b64, hash_b64)
                )
                target_uid = cursor.lastrowid

            # 2. Check if already a member of this group
            cursor.execute("SELECT 1 FROM members WHERE group_id = ? AND user_id = ?", (group_id, target_uid))
            if cursor.fetchone():
                return False, f"{target_name} is already a member of this group."

            # 3. Add to members
            cursor.execute("INSERT INTO members (group_id, user_id) VALUES (?, ?)", (group_id, target_uid))

            # 4. Activity log
            by_str = f" by {added_by_name}" if added_by_name else ""
            cursor.execute(
                "INSERT INTO activity (group_id, description) VALUES (?, ?)",
                (group_id, f"{target_name} joined the group{by_str}")
            )

        return True, f"Successfully added {target_name} to the group."
    except Exception as e:
        return False, f"Failed to add member: {e}"
    finally:
        conn.close()

def remove_member_from_group(group_id: int, user_id: int) -> Tuple[bool, str]:
    """Safely remove a member from a group and rebalance any existing shared expenses."""
    conn = get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            # 1. Fetch member name
            cursor.execute("SELECT name FROM users WHERE id = ?", (user_id,))
            u_row = cursor.fetchone()
            u_name = u_row['name'] if u_row else f"User {user_id}"

            # 2. Remove membership
            cursor.execute("DELETE FROM members WHERE group_id = ? AND user_id = ?", (group_id, user_id))

            # 3. Get remaining members
            cursor.execute("SELECT user_id FROM members WHERE group_id = ?", (group_id,))
            remaining = [r[0] for r in cursor.fetchall()]

            if remaining:
                # 4. Find expenses in this group affected by this user's split
                cursor.execute("""
                    SELECT DISTINCT e.id, e.amount
                    FROM expenses e
                    JOIN splits s ON s.expense_id = e.id
                    WHERE e.group_id = ? AND s.user_id = ?
                """, (group_id, user_id))
                affected_expenses = cursor.fetchall()

                # Delete splits for removed user in this group
                cursor.execute("""
                    DELETE FROM splits 
                    WHERE user_id = ? AND expense_id IN (SELECT id FROM expenses WHERE group_id = ?)
                """, (user_id, group_id))

                # Rebalance equal splits among remaining group members
                for exp in affected_expenses:
                    eid, total_paise = exp['id'], exp['amount']
                    per_head = total_paise // len(remaining)
                    remainder = total_paise % len(remaining)
                    cursor.execute("DELETE FROM splits WHERE expense_id = ?", (eid,))
                    for idx, rem_uid in enumerate(remaining):
                        sh = per_head + (1 if idx < remainder else 0)
                        cursor.execute("INSERT INTO splits (expense_id, user_id, share) VALUES (?, ?, ?)", (eid, rem_uid, sh))

            # 5. Remove any pending reminders
            cursor.execute("DELETE FROM reminders WHERE group_id = ? AND (payer = ? OR payee = ?)", (group_id, user_id, user_id))

            # 6. Log activity
            cursor.execute("INSERT INTO activity (group_id, description) VALUES (?, ?)", (group_id, f"{u_name} was removed from the group."))

        return True, f"{u_name} has been removed from the group."
    except Exception as e:
        return False, f"Failed to remove member: {e}"
    finally:
        conn.close()

def set_group_budget(group_id: int, budget_paise: int, budget_type: str = "total") -> Tuple[bool, str]:
    """Set or remove target budget for a group (total, monthly, or yearly)."""
    if budget_type not in ("total", "monthly", "yearly"):
        budget_type = "total"
    conn = get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE groups_data SET budget = ?, budget_type = ? WHERE id = ?", (budget_paise, budget_type, group_id))
            type_label = {"total": "Total", "monthly": "Monthly", "yearly": "Yearly"}.get(budget_type, "Total")
            desc = f"Group {type_label.lower()} budget set to {format_inr(budget_paise)}" if budget_paise > 0 else "Group budget removed"
            cursor.execute("""
                INSERT INTO activity (group_id, description)
                VALUES (?, ?)
            """, (group_id, desc))
        return True, "Budget updated successfully."
    except Exception as e:
        return False, f"Error updating budget: {e}"
    finally:
        conn.close()

def get_group_budget_status(group_id: int) -> Dict[str, Any]:
    """Compute budget vs actual spend variance metrics for a group based on budget type (total, monthly, yearly)."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, category, budget, budget_type FROM groups_data WHERE id = ?", (group_id,))
        grp = cursor.fetchone()
        if not grp:
            return {"budget_paise": 0, "total_spent_paise": 0, "status": "unset", "budget_type": "total", "budget_type_label": "Total Budget", "period_label": "All Time", "all_time_spent_paise": 0}

        budget = grp['budget'] or 0
        b_type = (grp['budget_type'] or 'total').lower()
        if b_type not in ("total", "monthly", "yearly"):
            b_type = "total"

        type_labels = {
            "total": "Total Budget",
            "monthly": "Monthly Budget",
            "yearly": "Yearly Budget"
        }
        b_type_label = type_labels[b_type]

        now = datetime.now()
        if b_type == "monthly":
            period_prefix = now.strftime("%Y-%m")
            period_label = now.strftime("%B %Y")
            cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE group_id = ? AND substr(date, 1, 7) = ?", (group_id, period_prefix))
            total_spent = cursor.fetchone()[0]
        elif b_type == "yearly":
            period_prefix = now.strftime("%Y")
            period_label = now.strftime("%Y")
            cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE group_id = ? AND substr(date, 1, 4) = ?", (group_id, period_prefix))
            total_spent = cursor.fetchone()[0]
        else:
            period_label = "All Time"
            cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE group_id = ?", (group_id,))
            total_spent = cursor.fetchone()[0]

        cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE group_id = ?", (group_id,))
        all_time_spent = cursor.fetchone()[0]

        if budget <= 0:
            return {
                "group_id": group_id,
                "group_name": grp['name'],
                "category": grp['category'],
                "budget_paise": 0,
                "budget_type": b_type,
                "budget_type_label": b_type_label,
                "period_label": period_label,
                "total_spent_paise": total_spent,
                "all_time_spent_paise": all_time_spent,
                "remaining_paise": 0,
                "utilization_pct": 0.0,
                "status": "unset",
                "status_label": "No Budget Set",
                "badge_class": "badge-neutral"
            }

        remaining = budget - total_spent
        pct = (total_spent * 100.0) / budget

        if total_spent > budget:
            status = "exceeded"
            status_label = f"Over Budget by {format_inr(-remaining)}"
            badge_class = "badge-negative"
        elif pct >= 80.0:
            status = "warning"
            status_label = f"Near Limit ({pct:.1f}% Utilized)"
            badge_class = "badge-neutral"
        else:
            status = "normal"
            status_label = f"On Track ({pct:.1f}% Utilized)"
            badge_class = "badge-positive"

        return {
            "group_id": group_id,
            "group_name": grp['name'],
            "category": grp['category'],
            "budget_paise": budget,
            "budget_type": b_type,
            "budget_type_label": b_type_label,
            "period_label": period_label,
            "total_spent_paise": total_spent,
            "all_time_spent_paise": all_time_spent,
            "remaining_paise": remaining,
            "utilization_pct": pct,
            "status": status,
            "status_label": status_label,
            "badge_class": badge_class
        }
    finally:
        conn.close()

def get_all_group_budgets(user_id: int) -> List[Dict[str, Any]]:
    """Get budget vs actual metrics for all groups the user belongs to."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT g.id
            FROM groups_data g
            JOIN members m ON m.group_id = g.id
            WHERE m.user_id = ?
            ORDER BY g.name
        """, (user_id,))
        gids = [row['id'] for row in cursor.fetchall()]
    finally:
        conn.close()

    return [get_group_budget_status(gid) for gid in gids]
