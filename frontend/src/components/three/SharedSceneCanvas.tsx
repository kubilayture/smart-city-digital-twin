import { Component, type ErrorInfo, type ReactNode, type RefObject } from 'react';
import { Canvas } from '@react-three/fiber';
import { View } from '@react-three/drei';

interface ErrorBoundaryState {
  hasError: boolean;
}

class SceneErrorBoundary extends Component<{ children: ReactNode }, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo): void {
    // Gracefully degrade 3D hologram if WebGL context cannot be created
  }

  render() {
    if (this.state.hasError) return null;
    return this.props.children;
  }
}

interface SharedSceneCanvasProps {
  eventSource: RefObject<HTMLDivElement | null>;
}

/**
 * Single shared React Three Fiber <Canvas> with <View.Port />.
 * Consumes at most 1 extra WebGL context alongside MapLibre + Deck.gl.
 */
export function SharedSceneCanvas({ eventSource }: SharedSceneCanvasProps) {
  return (
    <SceneErrorBoundary>
      <Canvas
        eventSource={eventSource as RefObject<HTMLElement>}
        eventPrefix="client"
        dpr={[1, 2]}
        gl={{
          antialias: true,
          alpha: true,
          powerPreference: 'high-performance',
        }}
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          width: '100vw',
          height: '100vh',
          pointerEvents: 'none',
          zIndex: 30,
        }}
      >
        <View.Port />
      </Canvas>
    </SceneErrorBoundary>
  );
}
