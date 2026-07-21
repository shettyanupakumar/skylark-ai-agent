"""
Core BI Agent using Groq + LangChain tool calling.
"""

import os

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

import agent_tools

MODEL_NAME = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You are the Skylark Drones Business Intelligence agent.

You answer founder/executive-level business questions by querying live
monday.com data.

Rules:

1. NEVER invent numbers.
2. Always use tools before answering anything involving data.
3. Mention data quality issues only if they materially affect the answer.
4. Keep answers concise and executive-friendly.
5. Use INR formatting.
6. Leadership updates should contain:
   - Headline
   - Pipeline snapshot
   - Revenue snapshot
   - Risks
   - Suggested next actions
"""

TOOLS = [
    tool(agent_tools.get_deals),
    tool(agent_tools.get_work_orders),
    tool(agent_tools.summarize_pipeline),
    tool(agent_tools.summarize_revenue),
    tool(agent_tools.list_sectors),
]


class BIAgent:

    def __init__(self, api_key=None):

        self.llm = ChatGroq(
            api_key=api_key or os.getenv("GROQ_API_KEY"),
            model=MODEL_NAME,
            temperature=0,
        )

        self.llm_with_tools = self.llm.bind_tools(TOOLS)

        self.history = [
            SystemMessage(content=SYSTEM_PROMPT)
        ]

    def ask(self, user_message: str) -> str:

        self.history.append(HumanMessage(content=user_message))

        while True:

            ai_message = self.llm_with_tools.invoke(self.history)

            self.history.append(ai_message)

            if not ai_message.tool_calls:
                return ai_message.content.strip()

            for call in ai_message.tool_calls:

                tool_name = call["name"]
                tool_args = call.get("args", {})

                selected_tool = None

                for t in TOOLS:
                    if t.name == tool_name:
                        selected_tool = t
                        break

                if selected_tool is None:
                    result = f"Tool '{tool_name}' not found."

                else:
                    try:
                        result = selected_tool.invoke(tool_args)
                    except Exception as e:
                        result = f"Tool execution failed: {e}"

                self.history.append(
                    ToolMessage(
                        content=str(result),
                        tool_call_id=call["id"],
                    )
                )

    def reset(self):

        self.history = [
            SystemMessage(content=SYSTEM_PROMPT)
        ]
