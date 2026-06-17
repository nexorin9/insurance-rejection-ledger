import { Request, Response, NextFunction } from 'express';

export class ApiError extends Error {
  statusCode: number;
  details?: unknown;

  constructor(statusCode: number, message: string, details?: unknown) {
    super(message);
    this.statusCode = statusCode;
    this.details = details;
    this.name = 'ApiError';
  }
}

export class DbError extends ApiError {
  constructor(message: string, details?: unknown) {
    super(500, message, details);
    this.name = 'DbError';
  }
}

export function errorMiddleware(
  err: Error,
  _req: Request,
  res: Response,
  _next: NextFunction
): void {
  if (err instanceof ApiError) {
    res.status(err.statusCode).json({
      error: err.message,
      details: err.details,
    });
    return;
  }

  console.error('[Unhandled Error]', err);
  res.status(500).json({
    error: 'Internal server error',
    details: process.env.NODE_ENV === 'development' ? err.message : undefined,
  });
}

export function requestLogger(
  req: Request,
  res: Response,
  next: NextFunction
): void {
  const start = Date.now();
  const { method, path } = req;

  res.on('finish', () => {
    const duration = Date.now() - start;
    console.log(
      JSON.stringify({
        type: 'request',
        method,
        path,
        statusCode: res.statusCode,
        durationMs: duration,
        timestamp: new Date().toISOString(),
      })
    );
  });

  next();
}

export function notFoundHandler(
  req: Request,
  res: Response,
  _next: NextFunction
): void {
  res.status(404).json({
    error: 'Not found',
    path: req.path,
  });
}

export function dbErrorHandler(
  err: Error,
  _req: Request,
  res: Response,
  _next: NextFunction
): void {
  console.error('[Database Error]', err);
  res.status(500).json({
    error: 'Database error',
    details: 'Failed to execute database operation',
  });
}

export function gracefulShutdown(
  db: { close: () => void } | null,
  server: { close: () => void } | null
): () => void {
  return () => {
    console.log('[Shutdown] Closing connections...');
    if (db) {
      try {
        db.close();
        console.log('[Shutdown] Database connection closed');
      } catch (e) {
        console.error('[Shutdown] Error closing database:', e);
      }
    }
    if (server) {
      (server.close as (cb?: () => void) => void)(() => {
        console.log('[Shutdown] Server closed');
      });
    }
  };
}
