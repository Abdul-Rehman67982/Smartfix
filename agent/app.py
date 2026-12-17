"""SmartFix AI conversational Gradio interface."""

from __future__ import annotations

import tempfile

import gradio as gr
from PIL import Image
from groq import APIError

from agent import SmartFixAgent
from models import AgentResponse


agent = SmartFixAgent()
THREAD_ID = "gradio-main"


def transcribe_voice(audio_path: str | None) -> tuple[str, str]:
    if not audio_path:
        return gr.update(), "Record or upload audio before transcribing."
    try:
        transcript = agent.transcribe_audio(audio_path)
    except (FileNotFoundError, ValueError) as exc:
        return gr.update(), f"Transcription failed: {exc}"
    except APIError as exc:
        return gr.update(), f"Speech-to-text service error: {exc}"
    return transcript, "Transcription complete. Review or edit it before continuing."


def _save_image(image: Image.Image | None) -> str | None:
    if image is None:
        return None
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    image.save(tmp.name, format="JPEG")
    return tmp.name


def format_response(response: AgentResponse) -> str:
    parts = [response.full_analysis]
    if response.safety_tips:
        parts.append("### Safety precautions\n" + "\n".join(
            f"- {tip}" for tip in response.safety_tips
        ))
    if response.is_emergency:
        parts.insert(0, "## EMERGENCY: stop and contact emergency services")
    if response.manual_sources:
        parts.append("### Manual sources\n" + "\n".join(
            f"- {source}" for source in response.manual_sources
        ))
    if response.integration_status == "pending":
        parts.append(
            "### Worker integration pending\n"
            "No backend request or worker booking was created."
        )
    if response.clarification_question:
        parts.append(f"**Please reply:** {response.clarification_question}")
    return "\n\n".join(parts)


def chat(
    message: str,
    history: list,
    image: Image.Image | None,
) -> tuple[list, str, str, str]:
    if not message.strip() and image is None:
        history = history + [
            {"role": "assistant", "content": "Please describe the problem first."}
        ]
        return history, "", "No analysis yet.", "No service manual excerpts retrieved."
    image_path = _save_image(image)
    try:
        response = agent.chat(
            text=message,
            image_path=image_path,
            thread_id=THREAD_ID,
        )
    except Exception as exc:
        history = history + [
            {"role": "user", "content": message or "Image uploaded"},
            {
                "role": "assistant",
                "content": f"I couldn't complete the analysis: {exc}",
            },
        ]
        return history, "", "Analysis unavailable.", "No service manual excerpts retrieved."

    history = history + [
        {"role": "user", "content": message or "Image uploaded"},
        {"role": "assistant", "content": format_response(response)},
    ]
    summary = response.problem_summary
    sources = "\n".join(response.manual_sources) or "No service manual excerpts retrieved."
    return history, "", summary, sources


def reset_conversation(history: list) -> tuple[list, str, str, str]:
    agent.reset(THREAD_ID)
    return [], "", "Conversation reset.", "No service manual excerpts retrieved."


with gr.Blocks(title="SmartFix AI") as demo:
    gr.Markdown(
        """
        # SmartFix AI
        ### Conversational home-maintenance assistant
        Describe the problem, upload a photo, or record audio. SmartFix assesses
        immediate danger before offering safe guidance.
        """
    )

    with gr.Row():
        with gr.Column(scale=1):
            image_input = gr.Image(
                label="Upload a photo (optional)",
                type="pil",
                height=260,
            )
            audio_input = gr.Audio(
                label="Record or upload voice (optional)",
                sources=["microphone", "upload"],
                type="filepath",
            )
            transcribe_btn = gr.Button("Transcribe Voice", variant="secondary")
            transcription_status = gr.Textbox(
                label="Speech-to-Text Status",
                interactive=False,
            )
        with gr.Column(scale=2):
            chatbot = gr.Chatbot(
                label="SmartFix conversation",
                height=480,
            )
            message = gr.Textbox(
                label="Your message",
                placeholder="e.g. My fan stopped working; I also smell burning.",
                lines=3,
            )
            with gr.Row():
                diy_btn = gr.Button("Try basic DIY troubleshooting", variant="secondary")
                worker_btn = gr.Button("Prefer a professional worker", variant="secondary")
                send_btn = gr.Button("Send", variant="primary")
                reset_btn = gr.Button("Reset conversation")

    with gr.Accordion("Analysis details", open=False):
        summary_output = gr.Textbox(label="Problem Summary", interactive=False)
        sources_output = gr.Textbox(
            label="Service Manual Sources",
            interactive=False,
            lines=4,
        )

    transcribe_btn.click(
        fn=transcribe_voice,
        inputs=[audio_input],
        outputs=[message, transcription_status],
    )
    send_btn.click(
        fn=chat,
        inputs=[message, chatbot, image_input],
        outputs=[chatbot, message, summary_output, sources_output],
    )
    message.submit(
        fn=chat,
        inputs=[message, chatbot, image_input],
        outputs=[chatbot, message, summary_output, sources_output],
    )
    diy_btn.click(
        fn=chat,
        inputs=[
            gr.State("I want to try basic safe DIY troubleshooting myself"),
            chatbot,
            image_input,
        ],
        outputs=[chatbot, message, summary_output, sources_output],
    )
    worker_btn.click(
        fn=chat,
        inputs=[
            gr.State("I prefer a professional worker"),
            chatbot,
            image_input,
        ],
        outputs=[chatbot, message, summary_output, sources_output],
    )
    reset_btn.click(
        fn=reset_conversation,
        inputs=[chatbot],
        outputs=[chatbot, message, summary_output, sources_output],
    )

    gr.Examples(
        examples=[
            ["My room fan has stopped and there is a burning smell.", None],
            ["The kitchen tap is leaking under the sink.", None],
            ["My air conditioner is on but not cooling.", None],
            ["I got an electric shock and see sparks near the socket.", None],
            ["My washing machine is loud and not draining.", None],
        ],
        inputs=[message, image_input],
        label="Try an example",
    )

    gr.Markdown(
        "<center><sub>SmartFix AI does not replace emergency services or "
        "qualified tradespeople.</sub></center>"
    )


if __name__ == "__main__":
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
        theme=gr.themes.Soft(),
    )
