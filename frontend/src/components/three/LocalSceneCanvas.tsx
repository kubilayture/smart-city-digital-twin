import { Component, useEffect, useRef, useState, type ErrorInfo, type ReactNode } from 'react';
import { Canvas } from '@react-three/fiber';
import { cn } from '../../lib/utils';

interface ErrorBoundaryState {
  hasError: boolean;
}

class LocalSceneErrorBoundary extends Component<{ children: ReactNode }, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo): void {
    // Gracefully degrade 3D widget if WebGL context cannot be created
  }

  render() {
    if (this.state.hasError) return null;
    return this.props.children;
  }
}

interface LocalSceneCanvasProps {
  children: ReactNode;
  className?: string;
}

/**
 * Local overflow-clipped R3F <Canvas> mounted directly inside the active module's 3D widget.
 * Because only one module 3D widget is mounted at a time, this uses at most 1 extra WebGL
 * context alongside MapLibre+Deck.gl, scrolls at native 120Hz with zero lag, never overflows
 * its card or drawer header, and pauses rendering via IntersectionObserver when scrolled out.
 */
export function LocalSceneCanvas({ children, className }: LocalSceneCanvasProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const [inView, setInView] = useState(true);

  useEffect(() => {
    const el = hostRef.current;
    if (!el || typeof IntersectionObserver === 'undefined') return;

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (entry) {
          setInView(entry.isIntersecting);
        }
      },
      { threshold: 0.02 },
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={hostRef}
      className={cn('relative h-full w-full overflow-hidden rounded-lg', className)}
    >
      <LocalSceneErrorBoundary>
        <Canvas
          dpr={[1, 1.5]}
          frameloop={inView ? 'always' : 'never'}
          gl={{
            antialias: true,
            alpha: true,
            powerPreference: 'high-performance',
          }}
          style={{
            width: '100%',
            height: '100%',
            display: 'block',
          }}
        >
          {children}
        </Canvas>
      </LocalSceneErrorBoundary>
    </div>
  );
}
