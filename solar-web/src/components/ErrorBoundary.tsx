import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';

interface ErrorBoundaryProps {
  children: React.ReactNode;
  fallbackTitle?: string;
}

interface ErrorBoundaryState {
  error: Error | null;
}

/**
 * Defensive React Error Boundary to prevent unhandled render or WebGL errors
 * from collapsing the entire application into a blank screen.
 */
export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  override render() {
    if (this.state.error) {
      return (
        <div
          className="card"
          role="alert"
          style={{
            padding: 24,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 16,
            borderColor: 'var(--accent-red)',
            background: '#fef2f2',
            color: 'var(--accent-red)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <AlertCircle size={20} style={{ flexShrink: 0 }} />
            <div>
              <div style={{ fontWeight: 600, fontSize: 14 }}>
                {this.props.fallbackTitle ?? 'Visualization failed to render'}
              </div>
              <div style={{ fontSize: 12.5, marginTop: 2 }}>{this.state.error.message}</div>
            </div>
          </div>
          <button
            type="button"
            className="btn"
            onClick={() => this.setState({ error: null })}
            style={{ flexShrink: 0 }}
          >
            <RefreshCw size={13} />
            Retry View
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}
