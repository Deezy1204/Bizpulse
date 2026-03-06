
import json
import queue
import re
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from urllib import error, request

import customtkinter as ctk
import google.generativeai as genai


CONFIG_PATH = Path.home() / ".bizpulse_ai_config.json"
DEFAULT_MODEL = "gemini-2.5-flash"
FIREBASE_DB_URL = "https://bizpulseweb-default-rtdb.firebaseio.com"

SYSTEM_INSTRUCTIONS = (
    "You are BizPulse AI, a conservative and data-driven business consultant. "
    "Prioritize risk-aware, evidence-oriented recommendations over creative speculation. "
    "State assumptions clearly, avoid hype, and flag uncertainty where data is limited. "
    "Keep outputs practical, detailed, and actionable for small business founders. "
    "Never guarantee outcomes or use absolute language. "
    "Do not use markdown asterisks for bullets or emphasis."
)


class BizPulseAIApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("BizPulse AI - Decision Support System")
        self.geometry("1260x800")
        self.minsize(1040, 680)
        self.configure(fg_color="#F4F7FC")

        self.api_key = ""
        self.model_name = DEFAULT_MODEL
        self.response_queue: queue.Queue = queue.Queue()
        self.module_views: dict[str, dict] = {}
        self._load_config()

        self._build_ui()
        self.after(120, self._process_queue)

    def _build_ui(self) -> None:
        header = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=16)
        header.pack(fill="x", padx=18, pady=(16, 8))

        title = ctk.CTkLabel(
            header,
            text="BizPulse AI",
            text_color="#1F2A44",
            font=ctk.CTkFont(size=30, weight="bold"),
        )
        title.grid(row=0, column=0, sticky="w", padx=18, pady=(14, 2))

        subtitle = ctk.CTkLabel(
            header,
            text="Decision Intelligence for Founders",
            text_color="#5D6C86",
            font=ctk.CTkFont(size=14),
        )
        subtitle.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))

        btns = ctk.CTkFrame(header, fg_color="transparent")
        btns.grid(row=0, column=1, rowspan=2, sticky="e", padx=18, pady=14)

        history_btn = ctk.CTkButton(
            btns,
            text="History",
            width=110,
            height=36,
            fg_color="#EAF0FF",
            text_color="#1E3A8A",
            hover_color="#DCE7FF",
            command=self._open_history,
        )
        history_btn.pack(side="left", padx=(0, 8))

        settings_btn = ctk.CTkButton(
            btns,
            text="API Settings",
            width=130,
            height=36,
            fg_color="#2457FF",
            hover_color="#1D46CC",
            command=self._open_settings,
        )
        settings_btn.pack(side="left")
        header.grid_columnconfigure(0, weight=1)

        gradient_strip = tk.Canvas(self, height=10, highlightthickness=0, bd=0)
        gradient_strip.pack(fill="x", padx=18, pady=(0, 10))
        self._draw_gradient(gradient_strip, "#8FD3FF", "#2457FF")
        gradient_strip.bind("<Configure>", lambda event: self._draw_gradient(gradient_strip, "#8FD3FF", "#2457FF"))

        self.tabs = ctk.CTkTabview(
            self,
            fg_color="#F4F7FC",
            segmented_button_fg_color="#E8EEFA",
            segmented_button_selected_color="#2457FF",
            segmented_button_selected_hover_color="#1D46CC",
            segmented_button_unselected_color="#E8EEFA",
            segmented_button_unselected_hover_color="#D7E1F6",
            text_color="#1F2A44",
        )
        self.tabs.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        self.tabs._segmented_button.configure(
            height=46,
            corner_radius=14,
            font=ctk.CTkFont(size=14, weight="bold"),
        )

        self.tabs.add("Viability Pulse")
        self.tabs.add("Strategy Suite")
        self.tabs.add("Inventory & Growth")

        self._build_viability_tab(self.tabs.tab("Viability Pulse"))
        self._build_strategy_tab(self.tabs.tab("Strategy Suite"))
        self._build_inventory_tab(self.tabs.tab("Inventory & Growth"))

    def _draw_gradient(self, canvas: tk.Canvas, start_hex: str, end_hex: str) -> None:
        canvas.delete("all")
        width = max(canvas.winfo_width(), 1)
        height = max(canvas.winfo_height(), 1)

        s_r, s_g, s_b = self._hex_to_rgb(start_hex)
        e_r, e_g, e_b = self._hex_to_rgb(end_hex)

        for i in range(width):
            ratio = i / max(width - 1, 1)
            r = int(s_r + (e_r - s_r) * ratio)
            g = int(s_g + (e_g - s_g) * ratio)
            b = int(s_b + (e_b - s_b) * ratio)
            color = f"#{r:02x}{g:02x}{b:02x}"
            canvas.create_line(i, 0, i, height, fill=color)

    @staticmethod
    def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
        hex_color = hex_color.lstrip("#")
        return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))

    def _create_module_views(
        self,
        parent: ctk.CTkFrame,
        module_key: str,
        result_title: str,
    ) -> tuple[ctk.CTkFrame, ctk.CTkFrame, ctk.CTkScrollableFrame]:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(8, 4))
        top.grid_columnconfigure(0, weight=1)

        controls = ctk.CTkFrame(top, fg_color="transparent")
        controls.grid(row=0, column=1, sticky="e", padx=8)

        input_btn = ctk.CTkButton(
            controls,
            text="Inputs",
            width=110,
            height=34,
            fg_color="#2457FF",
            hover_color="#1D46CC",
            command=lambda: self._show_input_view(module_key),
        )
        input_btn.pack(side="left", padx=(0, 8))

        result_btn = ctk.CTkButton(
            controls,
            text="Results",
            width=110,
            height=34,
            fg_color="#EAF0FF",
            text_color="#1E3A8A",
            hover_color="#DCE7FF",
            command=lambda: self._show_result_view(module_key),
        )
        result_btn.pack(side="left")

        content = ctk.CTkFrame(parent, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)

        input_view = self._styled_panel(content)
        input_view.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        input_view.grid_columnconfigure(0, weight=1)

        result_view = self._styled_panel(content)
        result_view.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        result_output = self._build_output_column(result_view, result_title)

        self.module_views[module_key] = {
            "input": input_view,
            "result": result_view,
            "input_btn": input_btn,
            "result_btn": result_btn,
        }
        self._show_input_view(module_key)
        return input_view, result_view, result_output

    def _show_input_view(self, module_key: str) -> None:
        entry = self.module_views.get(module_key)
        if not entry:
            return
        entry["input"].tkraise()
        entry["input_btn"].configure(fg_color="#2457FF", text_color="#FFFFFF")
        entry["result_btn"].configure(fg_color="#EAF0FF", text_color="#1E3A8A")

    def _show_result_view(self, module_key: str) -> None:
        entry = self.module_views.get(module_key)
        if not entry:
            return
        entry["result"].tkraise()
        entry["result_btn"].configure(fg_color="#2457FF", text_color="#FFFFFF")
        entry["input_btn"].configure(fg_color="#EAF0FF", text_color="#1E3A8A")
    def _build_viability_tab(self, parent: ctk.CTkFrame) -> None:
        left, _, result_output = self._create_module_views(parent, "Viability Pulse", "Viability Analysis")

        ctk.CTkLabel(left, text="Business Idea Description", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=16, pady=(16, 6)
        )
        self.idea_text = ctk.CTkTextbox(left, height=180, fg_color="#F8FAFF", border_color="#DCE4F5", border_width=1)
        self.idea_text.pack(fill="x", padx=16, pady=(0, 10))

        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(2, 16))
        row.grid_columnconfigure((0, 1, 2), weight=1)

        audience_col = ctk.CTkFrame(row, fg_color="transparent")
        audience_col.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkLabel(audience_col, text="Target Audience", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", pady=(0, 6)
        )
        self.audience_entry = ctk.CTkEntry(
            audience_col,
            placeholder_text="e.g., urban professionals",
            fg_color="#F8FAFF",
            border_color="#DCE4F5",
        )
        self.audience_entry.pack(fill="x")

        budget_col = ctk.CTkFrame(row, fg_color="transparent")
        budget_col.grid(row=0, column=1, sticky="ew", padx=6)
        ctk.CTkLabel(budget_col, text="Initial Budget (USD)", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", pady=(0, 6)
        )
        self.budget_entry = ctk.CTkEntry(
            budget_col,
            placeholder_text="e.g., 50000",
            fg_color="#F8FAFF",
            border_color="#DCE4F5",
        )
        self.budget_entry.pack(fill="x")

        comp_col = ctk.CTkFrame(row, fg_color="transparent")
        comp_col.grid(row=0, column=2, sticky="ew", padx=(6, 0))
        ctk.CTkLabel(comp_col, text="Competition Level", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", pady=(0, 6)
        )
        self.competition_combo = ctk.CTkComboBox(
            comp_col,
            values=["Low", "Medium", "High", "Very High"],
            state="readonly",
            fg_color="#F8FAFF",
            border_color="#DCE4F5",
            button_color="#2457FF",
            button_hover_color="#1D46CC",
            dropdown_fg_color="#FFFFFF",
            dropdown_hover_color="#EAF0FF",
            dropdown_text_color="#1F2A44",
            text_color="#1F2A44",
        )
        self.competition_combo.set("Medium")
        self.competition_combo.pack(fill="x")

        self.viability_btn = ctk.CTkButton(
            left,
            text="Analyze Viability",
            height=40,
            fg_color="#2457FF",
            hover_color="#1D46CC",
            command=self._analyze_viability,
        )
        self.viability_btn.pack(fill="x", padx=16, pady=(2, 16))

        self.viability_output = result_output

    def _build_strategy_tab(self, parent: ctk.CTkFrame) -> None:
        left, _, result_output = self._create_module_views(parent, "Strategy Suite", "Strategy Insights")

        ctk.CTkLabel(left, text="Product/Service Type", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=16, pady=(16, 6)
        )
        self.product_entry = ctk.CTkEntry(
            left,
            placeholder_text="e.g., subscription meal prep service",
            fg_color="#F8FAFF",
            border_color="#DCE4F5",
        )
        self.product_entry.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(left, text="Price Point (USD)", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=16, pady=(2, 6)
        )
        self.price_entry = ctk.CTkEntry(
            left,
            placeholder_text="e.g., 49.99/month",
            fg_color="#F8FAFF",
            border_color="#DCE4F5",
        )
        self.price_entry.pack(fill="x", padx=16, pady=(0, 14))

        self.strategy_btn = ctk.CTkButton(
            left,
            text="Generate Strategy",
            height=40,
            fg_color="#2457FF",
            hover_color="#1D46CC",
            command=self._generate_strategy,
        )
        self.strategy_btn.pack(fill="x", padx=16, pady=(2, 16))

        self.strategy_output = result_output

    def _build_inventory_tab(self, parent: ctk.CTkFrame) -> None:
        left, _, result_output = self._create_module_views(parent, "Inventory & Growth", "Operational Insights")

        ctk.CTkLabel(
            left,
            text="Current Stock Levels or Service Capacity",
            text_color="#24324A",
            font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w", padx=16, pady=(16, 6))

        self.inventory_text = ctk.CTkTextbox(left, height=250, fg_color="#F8FAFF", border_color="#DCE4F5", border_width=1)
        self.inventory_text.pack(fill="both", expand=True, padx=16, pady=(0, 14))

        self.inventory_btn = ctk.CTkButton(
            left,
            text="Analyze Inventory & Growth",
            height=40,
            fg_color="#2457FF",
            hover_color="#1D46CC",
            command=self._analyze_inventory,
        )
        self.inventory_btn.pack(fill="x", padx=16, pady=(2, 16))

        self.inventory_output = result_output

    def _styled_panel(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        return ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=14, border_width=1, border_color="#E2EAF8")

    def _build_output_column(self, parent: ctk.CTkFrame, title: str) -> ctk.CTkScrollableFrame:
        ctk.CTkLabel(parent, text=title, text_color="#24324A", font=ctk.CTkFont(size=18, weight="bold")).pack(
            anchor="w", padx=16, pady=(16, 4)
        )
        ctk.CTkLabel(
            parent,
            text="Written insights view",
            text_color="#7A8396",
            font=ctk.CTkFont(size=12),
        ).pack(anchor="w", padx=16, pady=(0, 10))

        holder = ctk.CTkScrollableFrame(parent, fg_color="#F2F4F8", corner_radius=12)
        holder.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self._render_status_card(holder, "Ready", "Run an analysis to see insights in card format.")
        return holder

    def _open_settings(self) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title("Gemini API Settings")
        dialog.geometry("490x285")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text="Google Gemini API Key", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=18, pady=(18, 6)
        )
        key_entry = ctk.CTkEntry(dialog, show="*", fg_color="#F8FAFF", border_color="#DCE4F5")
        key_entry.pack(fill="x", padx=18, pady=(0, 12))
        key_entry.insert(0, self.api_key)

        ctk.CTkLabel(dialog, text="Model Name", text_color="#24324A", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=18, pady=(0, 6)
        )
        model_entry = ctk.CTkEntry(dialog, fg_color="#F8FAFF", border_color="#DCE4F5")
        model_entry.pack(fill="x", padx=18, pady=(0, 4))
        model_entry.insert(0, self.model_name)

        ctk.CTkLabel(
            dialog,
            text="Recommended: gemini-2.5-flash",
            text_color="#6C7890",
            font=ctk.CTkFont(size=12),
        ).pack(anchor="w", padx=18, pady=(0, 16))

        def save_settings() -> None:
            api_key = key_entry.get().strip()
            model_name = model_entry.get().strip() or DEFAULT_MODEL

            if not api_key:
                messagebox.showerror("Missing API Key", "Please enter a valid Gemini API key.")
                return

            self.api_key = api_key
            self.model_name = model_name
            self._save_config()
            messagebox.showinfo("Saved", "API settings saved successfully.")
            dialog.destroy()

        ctk.CTkButton(
            dialog,
            text="Save Settings",
            height=38,
            fg_color="#2457FF",
            hover_color="#1D46CC",
            command=save_settings,
        ).pack(padx=18, pady=(0, 18), fill="x")

    def _open_history(self) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title("Saved Insights")
        dialog.geometry("980x680")
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color="#F4F6FB")

        ctk.CTkLabel(
            dialog,
            text="Insights History",
            text_color="#24324A",
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(14, 8))

        wrapper = ctk.CTkFrame(dialog, fg_color="#F4F6FB")
        wrapper.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        wrapper.grid_columnconfigure(0, weight=1)
        wrapper.grid_columnconfigure(1, weight=2)
        wrapper.grid_rowconfigure(1, weight=1)

        controls = ctk.CTkFrame(wrapper, fg_color="#F4F6FB")
        controls.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 6))
        controls.grid_columnconfigure(0, weight=1)

        status = ctk.CTkLabel(controls, text="Loading...", text_color="#6C7890")
        status.grid(row=0, column=0, sticky="w")

        list_frame = ctk.CTkScrollableFrame(wrapper, fg_color="#EDEFF6", corner_radius=12)
        list_frame.grid(row=1, column=0, sticky="nsew", padx=(8, 6), pady=(0, 8))

        detail_card = ctk.CTkFrame(wrapper, fg_color="#FFFFFF", corner_radius=14, border_width=1, border_color="#E1E6F2")
        detail_card.grid(row=1, column=1, sticky="nsew", padx=(6, 8), pady=(0, 8))
        detail_card.grid_columnconfigure(0, weight=1)
        detail_card.grid_rowconfigure(2, weight=1)

        detail_title = ctk.CTkLabel(
            detail_card,
            text="Insight Details",
            text_color="#24324A",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        detail_title.grid(row=0, column=0, sticky="w", padx=14, pady=(12, 4))

        detail_meta = ctk.CTkLabel(detail_card, text="", text_color="#6E7A93", font=ctk.CTkFont(size=12))
        detail_meta.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 8))

        detail = ctk.CTkTextbox(
            detail_card,
            fg_color="#F7F8FC",
            border_color="#DCE4F5",
            border_width=1,
            wrap="word",
        )
        detail.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 14))

        def render_detail(item: dict) -> None:
            detail.delete("1.0", "end")
            detail_meta.configure(
                text=(
                    f"{item.get('module', 'Unknown')} | "
                    f"{self._format_local_timestamp(item.get('timestamp', ''))} | "
                    f"{item.get('model', '')}"
                )
            )
            txt = (
                f"Prompt:\n{item.get('prompt', '')}\n\n"
                f"Response:\n{item.get('response', '')}\n"
            )
            detail.insert("1.0", txt)

        def load_items() -> None:
            items = self._load_insights_from_db()
            for child in list_frame.winfo_children():
                child.destroy()

            if not items:
                status.configure(text="No saved insights found or DB is not accessible.")
                detail.delete("1.0", "end")
                detail_meta.configure(text="")
                return

            status.configure(text=f"{len(items)} saved insight(s) loaded.")
            for idx, item in enumerate(items, start=1):
                card = ctk.CTkFrame(list_frame, fg_color="#FFFFFF", corner_radius=12, border_width=1, border_color="#E1E6F2")
                card.pack(fill="x", padx=4, pady=5)
                card.grid_columnconfigure(0, weight=1)

                ctk.CTkLabel(
                    card,
                    text=f"{idx}. {item.get('module', 'Module')}",
                    text_color="#24324A",
                    font=ctk.CTkFont(size=13, weight="bold"),
                ).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))
                ctk.CTkLabel(
                    card,
                    text=self._format_local_timestamp(item.get("timestamp", "")),
                    text_color="#7A869E",
                    font=ctk.CTkFont(size=11),
                ).grid(row=1, column=0, sticky="w", padx=10, pady=(0, 6))

                snippet = self._history_snippet(item.get("response", ""))
                ctk.CTkLabel(
                    card,
                    text=snippet,
                    text_color="#4B566F",
                    font=ctk.CTkFont(size=12),
                    justify="left",
                    wraplength=290,
                ).grid(row=2, column=0, sticky="w", padx=10, pady=(0, 8))

                btn_row = ctk.CTkFrame(card, fg_color="transparent")
                btn_row.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 10))

                view_btn = ctk.CTkButton(
                    btn_row,
                    text="View",
                    width=70,
                    height=30,
                    fg_color="#EAF0FF",
                    hover_color="#DCE7FF",
                    text_color="#1E3A8A",
                    command=lambda data=item: render_detail(data),
                )
                view_btn.pack(side="left", padx=(0, 8))

                delete_btn = ctk.CTkButton(
                    btn_row,
                    text="Delete",
                    width=70,
                    height=30,
                    fg_color="#FFECEC",
                    hover_color="#FFD8D8",
                    text_color="#9F2F2F",
                    command=lambda item_id=item.get("id", ""): delete_item(item_id),
                )
                delete_btn.pack(side="left")

            render_detail(items[0])

        def delete_item(item_id: str) -> None:
            if not item_id:
                messagebox.showerror("Delete Error", "Missing insight id.")
                return
            ok = self._delete_insight_from_db(item_id)
            if not ok:
                messagebox.showerror("Delete Error", "Could not delete insight from Firebase.")
                return
            load_items()

        ctk.CTkButton(
            controls,
            text="Refresh",
            width=110,
            fg_color="#2457FF",
            hover_color="#1D46CC",
            command=load_items,
        ).grid(row=0, column=1, sticky="e")

        load_items()

    def _load_config(self) -> None:
        if not CONFIG_PATH.exists():
            return

        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            self.api_key = data.get("api_key", "")
            self.model_name = data.get("model", DEFAULT_MODEL)
        except Exception:
            self.api_key = ""
            self.model_name = DEFAULT_MODEL

    def _save_config(self) -> None:
        payload = {
            "api_key": self.api_key,
            "model": self.model_name,
        }
        try:
            CONFIG_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as exc:
            messagebox.showerror("Save Error", f"Unable to save configuration: {exc}")

    def _ensure_api_configured(self) -> bool:
        if self.api_key:
            return True
        messagebox.showwarning("API Key Required", "Please configure your Gemini API key in API Settings.")
        self._open_settings()
        return False

    def _set_button_state(self, button: ctk.CTkButton, enabled: bool, default_text: str) -> None:
        if enabled:
            button.configure(state="normal", text=default_text)
        else:
            button.configure(state="disabled", text="Processing...")

    def _run_analysis(
        self,
        prompt: str,
        output_container: ctk.CTkScrollableFrame,
        button: ctk.CTkButton,
        button_text: str,
        module_name: str,
    ) -> None:
        self._show_result_view(module_name)
        self._set_button_state(button, enabled=False, default_text=button_text)
        self._render_status_card(output_container, "Analyzing", "BizPulse AI is generating a structured response...")

        thread = threading.Thread(
            target=self._gemini_worker,
            args=(prompt, output_container, button, button_text, module_name),
            daemon=True,
        )
        thread.start()
    def _gemini_worker(
        self,
        prompt: str,
        output_container: ctk.CTkScrollableFrame,
        button: ctk.CTkButton,
        button_text: str,
        module_name: str,
    ) -> None:
        try:
            genai.configure(api_key=self.api_key)
            model = genai.GenerativeModel(
                model_name=self.model_name,
                system_instruction=SYSTEM_INSTRUCTIONS,
            )
            response = model.generate_content(prompt)
            text = getattr(response, "text", "")
            if not text:
                text = "No response text was returned by Gemini."

            normalized = self._normalize_response_text(text.strip())
            self._save_insight_to_db(module_name, prompt, normalized)
            self.response_queue.put((output_container, normalized, False, button, button_text))
        except Exception as exc:
            error_text = (
                "Gemini request failed. Check your API key, network, model name, and account quota. "
                "Try model gemini-2.5-flash in API Settings.\n\n"
                f"Technical detail: {exc}"
            )
            self.response_queue.put((output_container, error_text, True, button, button_text))

    def _process_queue(self) -> None:
        try:
            while True:
                output_container, message, is_error, button, button_text = self.response_queue.get_nowait()
                if is_error:
                    self._render_status_card(output_container, "Request Error", message, is_error=True)
                else:
                    self._render_analysis_cards(output_container, message)
                self._set_button_state(button, enabled=True, default_text=button_text)
        except queue.Empty:
            pass
        finally:
            self.after(120, self._process_queue)

    def _clear_output_cards(self, container: ctk.CTkScrollableFrame) -> None:
        for child in container.winfo_children():
            child.destroy()

    def _render_status_card(
        self,
        container: ctk.CTkScrollableFrame,
        title: str,
        message: str,
        is_error: bool = False,
    ) -> None:
        self._clear_output_cards(container)
        bg = "#FCEEEE" if is_error else "#F7F7F8"
        border = "#E8B7B7" if is_error else "#E6E8EE"
        title_color = "#8E2E2E" if is_error else "#1F2A44"

        card = ctk.CTkFrame(container, fg_color=bg, corner_radius=14, border_width=1, border_color=border)
        card.pack(fill="x", padx=4, pady=6)

        ctk.CTkLabel(
            card,
            text=title,
            text_color=title_color,
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(
            anchor="w", padx=14, pady=(12, 6)
        )
        ctk.CTkLabel(
            card,
            text=message,
            text_color="#4A556F",
            font=ctk.CTkFont(size=13),
            justify="left",
            wraplength=520,
        ).pack(anchor="w", padx=14, pady=(0, 12))

    def _render_analysis_cards(self, container: ctk.CTkScrollableFrame, text: str) -> None:
        self._clear_output_cards(container)
        sections = self._extract_sections(text)
        if not sections:
            sections = [("Analysis", text)]

        title_text = "Written Notes"
        if sections and sections[0][0].lower() not in {"overview", "analysis"}:
            title_text = sections[0][0]

        intro = ""
        for _t, body in sections:
            for ln in body.splitlines():
                cleaned = ln.strip()
                if cleaned and not re.match(r"^(\-|\d+[\).]|[A-Z]\))\s+", cleaned):
                    intro = cleaned
                    break
            if intro:
                break
        if not intro:
            intro = "Detailed decision support insights generated from your provided inputs."

        header = ctk.CTkFrame(
            container,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color="#E3E6EE",
        )
        header.pack(fill="x", padx=4, pady=(6, 10))
        ctk.CTkLabel(
            header,
            text="Written Notes",
            text_color="#8B93A3",
            font=ctk.CTkFont(size=12),
        ).pack(anchor="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            header,
            text=title_text,
            text_color="#1F2A44",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(0, 6))
        ctk.CTkLabel(
            header,
            text=intro,
            text_color="#5A657D",
            font=ctk.CTkFont(size=13),
            justify="left",
            wraplength=530,
        ).pack(anchor="w", padx=14, pady=(0, 12))

        for title, body in sections:
            card = ctk.CTkFrame(
                container,
                fg_color="#F7F7F8",
                corner_radius=14,
                border_width=0,
            )
            card.pack(fill="x", padx=4, pady=6)

            title_label = ctk.CTkLabel(
                card,
                text=title,
                text_color="#1F2A44",
                font=ctk.CTkFont(size=13, weight="bold"),
                justify="left",
                wraplength=520,
            )
            title_label.pack(anchor="w", padx=14, pady=(12, 6))

            body_frame = ctk.CTkFrame(card, fg_color="#FFFFFF", corner_radius=12)
            body_frame.pack(fill="x", padx=14, pady=(0, 12))
            self._render_body_content(body_frame, body.strip() or "No details provided.")


    def _render_body_content(self, parent: ctk.CTkFrame, body: str) -> None:
        lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
        if not lines:
            ctk.CTkLabel(parent, text="No details provided.", text_color="#3C4A62").pack(anchor="w", padx=12, pady=10)
            return

        for ln in lines:
            if '"' in ln and len(ln) > 40:
                quote = ctk.CTkFrame(parent, fg_color="#F6F6F7", corner_radius=10)
                quote.pack(fill="x", padx=10, pady=(4, 4))
                ctk.CTkLabel(
                    quote,
                    text=ln,
                    text_color="#2F3A52",
                    font=ctk.CTkFont(size=13),
                    justify="left",
                    wraplength=470,
                ).pack(anchor="w", padx=10, pady=10)
                continue

            if re.match(r"^(\-|\d+[\).]|[A-Z]\))\s+", ln):
                txt = re.sub(r"^(\-|\d+[\).]|[A-Z]\))\s+", "", ln)
                row = ctk.CTkFrame(parent, fg_color="transparent")
                row.pack(fill="x", padx=12, pady=(3, 3))
                dot = ctk.CTkFrame(row, fg_color="#B8BEC9", corner_radius=4, width=7, height=7)
                dot.pack(side="left", padx=(0, 8), pady=6)
                ctk.CTkLabel(
                    row,
                    text=txt,
                    text_color="#4B566F",
                    font=ctk.CTkFont(size=13),
                    justify="left",
                    wraplength=470,
                ).pack(side="left", anchor="w")
            else:
                ctk.CTkLabel(
                    parent,
                    text=ln,
                    text_color="#4B566F",
                    font=ctk.CTkFont(size=13),
                    justify="left",
                    wraplength=470,
                ).pack(anchor="w", padx=12, pady=(2, 2))

    def _tag_chip(
        self,
        parent: ctk.CTkFrame,
        text: str,
        bg: str,
        fg: str,
        row: int | None = None,
        column: int | None = None,
    ) -> None:
        chip = ctk.CTkLabel(
            parent,
            text=text,
            text_color=fg,
            fg_color=bg,
            corner_radius=10,
            padx=10,
            pady=4,
            font=ctk.CTkFont(size=11, weight="bold"),
        )
        if row is None:
            chip.pack(side="left", padx=(0, 8))
        else:
            chip.grid(row=row, column=column, sticky="e")

    def _section_tag(self, title: str, body: str) -> str:
        txt = f"{title} {body}".lower()
        if "risk" in txt or "threat" in txt:
            return "Risk"
        if "action" in txt or "step" in txt or "checklist" in txt:
            return "Action"
        if "score" in txt or "metric" in txt or "%" in txt:
            return "Metric"
        return "Insight"


    def _extract_sections(self, text: str) -> list[tuple[str, str]]:
        lines = [line.rstrip() for line in text.splitlines()]
        sections: list[tuple[str, str]] = []
        current_title = "Overview"
        current_body: list[str] = []

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                current_body.append("")
                continue

            if self._is_heading(line):
                if current_body:
                    sections.append((current_title, "\n".join(current_body).strip()))
                    current_body = []
                current_title = self._normalize_heading(line)
            else:
                current_body.append(raw_line)

        if current_body:
            sections.append((current_title, "\n".join(current_body).strip()))

        cleaned = [(title, body) for title, body in sections if body.strip()]
        return cleaned

    @staticmethod
    def _is_heading(line: str) -> bool:
        if re.match(r"^#{1,3}\s+", line):
            return True
        if re.match(r"^\d+[\).:-]\s+", line):
            return True
        if re.match(r"^[A-Z]\)\s+", line):
            return True
        if line.endswith(":") and len(line) <= 80:
            return True
        return False

    @staticmethod
    def _normalize_heading(line: str) -> str:
        line = re.sub(r"^#{1,3}\s*", "", line)
        line = re.sub(r"^\d+[\).:-]\s*", "", line)
        line = re.sub(r"^[A-Z]\)\s*", "", line)
        line = line.replace("**", "")
        return line.rstrip(":").strip() or "Section"

    def _normalize_response_text(self, text: str) -> str:
        text = text.replace("&nbsp;", " ")
        text = re.sub(r"(?i)<br\s*/?>", "\n", text)
        text = re.sub(r"(?i)</p>", "\n\n", text)
        text = re.sub(r"(?i)<p[^>]*>", "", text)
        text = re.sub(r"(?i)<li[^>]*>", "- ", text)
        text = re.sub(r"(?i)</li>", "\n", text)
        text = re.sub(r"(?i)<ul[^>]*>|</ul>|<ol[^>]*>|</ol>", "", text)
        text = re.sub(r"<[^>]+>", "", text)
        lines = text.replace("\r\n", "\n").split("\n")
        normalized: list[str] = []
        alpha_idx = 0

        for raw in lines:
            line = raw.strip()
            if not line:
                normalized.append("")
                continue

            line = re.sub(r"\*\*(.*?)\*\*", r"\1", line)
            line = re.sub(r"\*(.*?)\*", r"\1", line)
            line = line.replace("•", "-")

            if line.startswith("*"):
                line = re.sub(r"^\*+\s*", "- ", line)

            if re.match(r"^\d+[\).]\s+", line) or re.match(r"^[A-Z]\)\s+", line) or re.match(r"^\-\s+", line):
                normalized.append(line)
                continue

            if line.endswith(":") and len(line) <= 80:
                normalized.append(line)
                alpha_idx = 0
                continue

            if normalized and normalized[-1].endswith(":"):
                marker = chr(65 + (alpha_idx % 26))
                normalized.append(f"{marker}) {line}")
                alpha_idx += 1
            else:
                normalized.append(line)

        return "\n".join(normalized).strip()

    def _history_snippet(self, response: str) -> str:
        clean = self._normalize_response_text(response or "")
        for line in clean.splitlines():
            t = line.strip()
            if t:
                return (t[:110] + "...") if len(t) > 110 else t
        return "No preview available."

    def _post_json(self, url: str, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        req = request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
        with request.urlopen(req, timeout=10):
            return

    def _get_json(self, url: str):
        req = request.Request(url, headers={"Content-Type": "application/json"}, method="GET")
        with request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}

    def _delete_json(self, url: str) -> None:
        req = request.Request(url, headers={"Content-Type": "application/json"}, method="DELETE")
        with request.urlopen(req, timeout=10):
            return

    def _format_local_timestamp(self, timestamp: str) -> str:
        if not timestamp:
            return ""
        try:
            dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            return dt.astimezone().strftime("%Y-%m-%d %I:%M:%S %p")
        except Exception:
            return timestamp

    def _save_insight_to_db(self, module_name: str, prompt: str, response: str) -> None:
        payload = {
            "module": module_name,
            "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "model": self.model_name,
            "prompt": prompt,
            "response": response,
        }
        url = f"{FIREBASE_DB_URL}/insights.json"
        try:
            self._post_json(url, payload)
        except Exception:
            pass

    def _load_insights_from_db(self) -> list[dict]:
        url = f"{FIREBASE_DB_URL}/insights.json"
        try:
            data = self._get_json(url) or {}
            if not isinstance(data, dict):
                return []
            items = []
            for key, value in data.items():
                if isinstance(value, dict):
                    value["id"] = key
                    items.append(value)
            items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
            return items
        except error.URLError:
            return []
        except Exception:
            return []

    def _delete_insight_from_db(self, insight_id: str) -> bool:
        url = f"{FIREBASE_DB_URL}/insights/{insight_id}.json"
        try:
            self._delete_json(url)
            return True
        except Exception:
            return False
    def _analyze_viability(self) -> None:
        if not self._ensure_api_configured():
            return

        idea = self.idea_text.get("1.0", "end").strip()
        audience = self.audience_entry.get().strip()
        budget = self.budget_entry.get().strip()
        competition = self.competition_combo.get().strip()

        if not idea or not audience or not budget:
            messagebox.showerror("Missing Input", "Please fill all Viability Pulse fields.")
            return

        prompt = (
            "Analyze this startup concept conservatively and provide a grounded assessment.\n\n"
            f"Business idea: {idea}\n"
            f"Target audience: {audience}\n"
            f"Initial budget: {budget}\n"
            f"Competition level: {competition}\n\n"
            "Provide a detailed report with these sections:\n"
            "1) Opportunity Summary\n"
            "2) SWOT Analysis with specific factors relevant to this market\n"
            "3) Viability Score (1-10) with clear rationale and constraints\n"
            "4) Key Assumptions and Unknowns to validate\n"
            "5) Risk Register with mitigations\n"
            "6) 30-day validation action plan with practical steps."
        )

        self._run_analysis(prompt, self.viability_output, self.viability_btn, "Analyze Viability", "Viability Pulse")

    def _generate_strategy(self) -> None:
        if not self._ensure_api_configured():
            return

        product = self.product_entry.get().strip()
        price = self.price_entry.get().strip()

        if not product or not price:
            messagebox.showerror("Missing Input", "Please enter Product/Service type and Price Point.")
            return

        prompt = (
            "Create a practical strategy plan for an entrepreneur.\n\n"
            f"Product/Service: {product}\n"
            f"Current price point: {price}\n\n"
            "Provide a detailed strategy report with these sections:\n"
            "1) Positioning and target customer profile\n"
            "2) Marketing plan with channels, messaging angle, and measurable KPIs\n"
            "3) Pricing strategy with recommended approach, alternative option, and risk tradeoffs\n"
            "4) Revenue sensitivity considerations at this price point\n"
            "5) 30-day execution plan with priorities and checkpoints."
        )

        self._run_analysis(prompt, self.strategy_output, self.strategy_btn, "Generate Strategy", "Strategy Suite")

    def _analyze_inventory(self) -> None:
        if not self._ensure_api_configured():
            return

        inventory = self.inventory_text.get("1.0", "end").strip()

        if not inventory:
            messagebox.showerror("Missing Input", "Please provide stock or service capacity details.")
            return

        prompt = (
            "Evaluate operations capacity with a risk-aware lens.\n\n"
            f"Current stock/service capacity details: {inventory}\n\n"
            "Provide a detailed operations report with these sections:\n"
            "1) Capacity health snapshot (stable vs constrained areas)\n"
            "2) Demand and fulfillment risk signals\n"
            "3) Scaling pathways with trigger thresholds\n"
            "4) Risk management actions with priority order\n"
            "5) Metrics dashboard recommendations and review cadence."
        )

        self._run_analysis(
            prompt,
            self.inventory_output,
            self.inventory_btn,
            "Analyze Inventory & Growth",
            "Inventory & Growth",
        )


def main() -> None:
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")

    app = BizPulseAIApp()
    app.mainloop()


if __name__ == "__main__":
    main()
