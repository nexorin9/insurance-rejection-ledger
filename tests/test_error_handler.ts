import { ApiError, DbError } from '../src/api/error_handler';

describe('ApiError', () => {
  it('should create ApiError with statusCode, message and details', () => {
    const err = new ApiError(400, 'Bad request', { field: 'name' });
    expect(err.statusCode).toBe(400);
    expect(err.message).toBe('Bad request');
    expect(err.details).toEqual({ field: 'name' });
    expect(err.name).toBe('ApiError');
  });

  it('should default details to undefined', () => {
    const err = new ApiError(404, 'Not found');
    expect(err.details).toBeUndefined();
  });
});

describe('DbError', () => {
  it('should create DbError with 500 status', () => {
    const err = new DbError('Connection failed');
    expect(err.statusCode).toBe(500);
    expect(err.message).toBe('Connection failed');
    expect(err.name).toBe('DbError');
  });
});
