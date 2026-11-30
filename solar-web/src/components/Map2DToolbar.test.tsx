import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { Map2DToolbar, type LayerKey } from './Map2DToolbar';

const DEFAULT_VISIBLE: Record<LayerKey, boolean> = {
  buildings: true,
  trees: true,
  roof_facets: true,
  usable_area: true,
  panels: true,
};

describe('Map2DToolbar', () => {
  it('renders standard layer toggles and Edit Roof button', () => {
    const onStartEditRoof = vi.fn();
    render(
      <Map2DToolbar
        visible={DEFAULT_VISIBLE}
        onToggleLayer={vi.fn()}
        colorMode="heatmap"
        onToggleColorMode={vi.fn()}
        pitch3D={true}
        onTogglePitch={vi.fn()}
        onResetCamera={vi.fn()}
        drawingKeepOut={false}
        keepOutPtsCount={0}
        onStartKeepOut={vi.fn()}
        onFinishKeepOut={vi.fn()}
        onCancelKeepOut={vi.fn()}
        exclusionsCount={0}
        editingRoof={false}
        onStartEditRoof={onStartEditRoof}
      />,
    );

    expect(screen.getByText('Buildings (3D)')).toBeDefined();
    expect(screen.getByText('Solar Panels')).toBeDefined();
    const editBtn = screen.getByText('Edit Roof');
    expect(editBtn).toBeDefined();

    fireEvent.click(editBtn);
    expect(onStartEditRoof).toHaveBeenCalledTimes(1);
  });

  it('renders Save & Recalculate and Cancel buttons when editingRoof is active', () => {
    const onFinishEditRoof = vi.fn();
    const onCancelEditRoof = vi.fn();

    render(
      <Map2DToolbar
        visible={DEFAULT_VISIBLE}
        onToggleLayer={vi.fn()}
        colorMode="heatmap"
        onToggleColorMode={vi.fn()}
        pitch3D={true}
        onTogglePitch={vi.fn()}
        onResetCamera={vi.fn()}
        drawingKeepOut={false}
        keepOutPtsCount={0}
        onStartKeepOut={vi.fn()}
        onFinishKeepOut={vi.fn()}
        onCancelKeepOut={vi.fn()}
        exclusionsCount={0}
        editingRoof={true}
        onFinishEditRoof={onFinishEditRoof}
        onCancelEditRoof={onCancelEditRoof}
      />,
    );

    const saveBtn = screen.getByText('Save & Recalculate');
    const cancelBtn = screen.getByText('Cancel');

    expect(saveBtn).toBeDefined();
    expect(cancelBtn).toBeDefined();

    fireEvent.click(saveBtn);
    expect(onFinishEditRoof).toHaveBeenCalledTimes(1);

    fireEvent.click(cancelBtn);
    expect(onCancelEditRoof).toHaveBeenCalledTimes(1);
  });

  it('displays Roof (Edited) and Reset to Auto when hasCustomFootprint is true', () => {
    const onResetCustomFootprint = vi.fn();

    render(
      <Map2DToolbar
        visible={DEFAULT_VISIBLE}
        onToggleLayer={vi.fn()}
        colorMode="heatmap"
        onToggleColorMode={vi.fn()}
        pitch3D={true}
        onTogglePitch={vi.fn()}
        onResetCamera={vi.fn()}
        drawingKeepOut={false}
        keepOutPtsCount={0}
        onStartKeepOut={vi.fn()}
        onFinishKeepOut={vi.fn()}
        onCancelKeepOut={vi.fn()}
        exclusionsCount={0}
        editingRoof={false}
        hasCustomFootprint={true}
        onResetCustomFootprint={onResetCustomFootprint}
      />,
    );

    expect(screen.getByText('Roof (Edited)')).toBeDefined();
    const resetBtn = screen.getByText('Reset to Auto');
    expect(resetBtn).toBeDefined();

    fireEvent.click(resetBtn);
    expect(onResetCustomFootprint).toHaveBeenCalledTimes(1);
  });
});
