# Round 1 POC

The existing UC-02 proof of concept is a four-node n8n workflow: Manual Trigger, Prepare Qualification Input, AI Tender Qualification, and Qualification Output. The POC is retained unchanged.

- [Workflow export](../n8n/workflow.json)
- [Workflow documentation](../n8n/workflow_documentation.md)
- [Recorded execution screenshot](../n8n/execution_screenshot.png)

The Round 2 MVP will evolve from this baseline into one end-to-end workflow, implemented in n8n or LangGraph, with an optional Streamlit or similar UI; it will add tender selection, structured company evidence, simplified reference matching, targeted questions, reassessment, and human review.
