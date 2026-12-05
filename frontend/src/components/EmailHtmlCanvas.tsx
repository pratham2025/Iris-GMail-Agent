import { useEffect, useRef } from "react";

interface EmailHtmlCanvasProps {
  html: string;
}

/**
 * Renders sanitized email HTML inside an isolated Shadow DOM root so sender
 * tables, banners, and inline styles match the original email without leaking CSS.
 */
export function EmailHtmlCanvas({ html }: EmailHtmlCanvasProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const shadowRef = useRef<ShadowRoot | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    if (!shadowRef.current) {
      shadowRef.current = host.shadowRoot || host.attachShadow({ mode: "open" });
    }

    shadowRef.current.innerHTML = `
      <style>
        :host {
          display: block;
          width: 100%;
          overflow-x: auto;
          background: #ffffff;
          color: #1f1f1f;
        }
        .iris-email-canvas {
          font-family: Arial, Helvetica, sans-serif;
          font-size: 14px;
          line-height: 1.5;
          color: #1f1f1f;
          background: #ffffff;
          word-break: break-word;
        }
        .iris-email-canvas img {
          max-width: 100%;
          height: auto;
        }
        .iris-email-canvas a {
          color: #0b57d0;
        }
      </style>
      <div class="iris-email-canvas">${html}</div>
    `;
  }, [html]);

  return <div ref={hostRef} className="w-full" />;
}
