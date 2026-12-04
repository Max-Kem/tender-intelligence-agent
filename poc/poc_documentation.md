# Round 1 POC

The existing UC-02 proof of concept is a four-node n8n workflow: Manual Trigger, Prepare Qualification Input, AI Tender Qualification, and Qualification Output. The POC is retained unchanged.

- [Workflow export](../n8n/workflow.json)
- [Workflow documentation](../n8n/workflow_documentation.md)
- [Recorded execution screenshot](../n8n/execution_screenshot.png)

The MVP builds on this baseline as an end-to-end workflow in LangGraph, with a Streamlit interface. It adds tender selection, structured company evidence, simplified reference matching, targeted questions, reassessment, and human review.
