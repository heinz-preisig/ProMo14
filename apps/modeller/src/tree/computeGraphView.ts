import type { Tree, ModelNode, ModelArc, GraphView, VisibleNode, VisibleArc, VisibleArcType, OpenArc, Knot } from '../types'
import { TreeOps } from './Tree'
import { MARGIN_X_LEFT, MARGIN_X_RIGHT, MARGIN_TOP, CONNECTOR_Y, PANEL, STORED_INSET } from '../scene/panel'

/**
 * Compute a GraphView for the given tree node.
 * This implements the three-panel layout from the old ProMo:
 * - Center: children of current tree node
 * - Left margin: ancestors stacked vertically
 * - Right margin: siblings of current tree node
 */
export function computeGraphView(
  viewNodeId: number,
  tree: Tree,
  modelNodes: Map<string, ModelNode>,
  modelArcs: Map<string, ModelArc>,
  layoutStore: Map<number, Map<string, { x: number; y: number }>>,
  openArcs: Map<number, OpenArc[]>,
  knotStore: Map<number, Map<string, Knot[]>>
): GraphView {
  const ops = new TreeOps(tree)
  const viewNode = tree.nodes.get(viewNodeId)
  if (!viewNode) return { treeNodeId: viewNodeId, nodes: [], arcs: [], openArcs: [] }

  const nodes: VisibleNode[] = []
  const arcs: VisibleArc[] = []
  const openArcsOut: VisibleArc[] = []
  const nodeMap = new Map<string, VisibleNode>() // id -> VisibleNode

  // Margin strips sit OUTSIDE the canonical panel — fixed scene
  // coordinates, independent of the viewport (see scene/panel.ts).
  const leftEdge = MARGIN_X_LEFT
  const rightEdge = MARGIN_X_RIGHT
  const topEdge = MARGIN_TOP

  // Helper to get position from layout store or auto-layout
  function getPosition(viewId: number, entityId: string, defaultX: number, defaultY: number) {
    const viewLayouts = layoutStore.get(viewId)
    if (viewLayouts) {
      const pos = viewLayouts.get(entityId)
      if (pos) return pos
    }
    return { x: defaultX, y: defaultY }
  }

  // --- Center panel: children of current tree node ---
  // Fallback for children without a stored position: row-wrapped grid
  // inside the panel — never spill into the margins.  The backend
  // assigns positions on write (backend/modeller/service.py
  // _complete_layout); this is defence in depth for legacy data.
  const children = viewNode.children
  const fbX = PANEL.right - STORED_INSET
  const fbY = PANEL.bottom - STORED_INSET
  const fbStep = 110
  const fbCols = Math.max(1, Math.floor((2 * fbX) / fbStep) + 1)
  children.forEach((childId: number, i: number) => {
    const child = tree.nodes.get(childId)!
    const isLeaf = child.iri !== undefined
    const id = String(childId)
    const pos = getPosition(viewNodeId, id,
      -fbX + (i % fbCols) * fbStep,
      -fbY + Math.floor(i / fbCols) * fbStep)
    const modelNode = isLeaf ? modelNodes.get(child.iri!) : undefined
    const visibleNode: VisibleNode = {
      id,
      type: isLeaf ? 'leaf' : 'composite',
      x: pos.x,
      y: pos.y,
      label: child.label,
      treeNodeId: childId,
      ...(isLeaf ? { modelNodeIri: child.iri } : {}),
      ...(modelNode ? { entityType: modelNode.entityType } : {}),
    }
    nodes.push(visibleNode)
    nodeMap.set(id, visibleNode)
  })

  // --- Left margin: ancestors ---
  const ancestors = ops.getAncestors(viewNodeId)
  const ancestorSpacing = 50
  const ancestorOffset = 20
  ancestors.forEach((ancestorId: number, i: number) => {
    const ancestor = tree.nodes.get(ancestorId)!
    const id = `ancestor-${ancestorId}`
    const pos = getPosition(viewNodeId, id, leftEdge, topEdge + 40 + ancestorOffset + i * ancestorSpacing)
    const visibleNode: VisibleNode = {
      id,
      type: 'ancestor',
      x: pos.x,
      y: pos.y,
      label: ancestor.label,
      treeNodeId: ancestorId,
    }
    nodes.push(visibleNode)
    nodeMap.set(id, visibleNode)
  })

  // --- Right margin: siblings ---
  const siblings = ops.getSiblings(viewNodeId)
  const siblingSpacing = 50
  const siblingOffset = 20
  siblings.forEach((siblingId: number, i: number) => {
    const sibling = tree.nodes.get(siblingId)!
    const id = `sibling-${siblingId}`
    const pos = getPosition(viewNodeId, id, rightEdge, topEdge + 40 + siblingOffset + i * siblingSpacing)
    const visibleNode: VisibleNode = {
      id,
      type: 'sibling',
      x: pos.x,
      y: pos.y,
      label: sibling.label,
      treeNodeId: siblingId,
    }
    nodes.push(visibleNode)
    nodeMap.set(id, visibleNode)
  })

  // --- Connector node (top center) ---
  if (viewNodeId !== tree.rootId) {
    const id = `connector-${viewNodeId}`
    const pos = getPosition(viewNodeId, id, 0, CONNECTOR_Y)
    const visibleNode: VisibleNode = {
      id,
      type: 'connector',
      x: pos.x,
      y: pos.y,
      label: viewNode.label,
      treeNodeId: viewNodeId,
    }
    nodes.push(visibleNode)
    nodeMap.set(id, visibleNode)
  }

  // --- Arcs: project flat model arcs into this view ---
  // For now, simplified: show arcs between children if both endpoints are in this view
  // Full implementation would use getArcOnNodeScene logic
  for (const [, arc] of modelArcs) {
    // Find owner tree nodes for source and target
    const sourceLeafId = findLeafForModelNode(arc.sourceIri, tree)
    const targetLeafId = findLeafForModelNode(arc.targetIri, tree)

    if (!sourceLeafId || !targetLeafId) continue

    // Check if both endpoints are visible in this view
    const sourceVisibleId = findVisibleId(sourceLeafId, viewNodeId, tree)
    const targetVisibleId = findVisibleId(targetLeafId, viewNodeId, tree)

    if (sourceVisibleId && targetVisibleId && sourceVisibleId !== targetVisibleId && nodeMap.has(sourceVisibleId) && nodeMap.has(targetVisibleId)) {
      const arcType: VisibleArcType = 'connection'
      // §15: arrowhead follows the reference direction, not draw order.
      const referenceReversed =
        (arc.referenceFrom ?? arc.sourceIri) === arc.targetIri
      arcs.push({
        modelArcIri: arc.iri,
        sourceId: sourceVisibleId,
        targetId: targetVisibleId,
        arcType,
        modelArcType: arc.arcType,
        knots: knotStore.get(viewNodeId)?.get(arc.iri) ?? [],
        referenceReversed,
      })
    }
  }

  // --- Open arcs: dangling ends attached wherever the owning composite is visible ---
  for (const [compositeId, openArcList] of openArcs) {
    const compositeVisibleId = findVisibleId(compositeId, viewNodeId, tree)
    if (!compositeVisibleId || !nodeMap.has(compositeVisibleId)) {
      // §33: a terminal declared on the view's own composite has no
      // composite node to hang off — at root the artefact's interface
      // would be invisible.  Dangle the stub off the anchor leaf; the
      // imagined peer has no node in this view.
      if (compositeId !== viewNodeId) continue
      for (const openArc of openArcList) {
        const anchorLeafId = findLeafForModelNode(openArc.externalIri, tree)
        if (anchorLeafId === null) continue
        const anchorVisibleId = findVisibleId(anchorLeafId, viewNodeId, tree)
        if (!anchorVisibleId || !nodeMap.has(anchorVisibleId)) continue
        const anchor = nodeMap.get(anchorVisibleId)!
        const idx = openArcsOut.filter(
          (a) => a.terminal && a.openEndId === anchorVisibleId).length
        const angle = -Math.PI / 2 + (idx - (openArcList.length - 1) / 2) * 0.55
        const stubLen = 60
        openArcsOut.push({
          modelArcIri: openArc.iri,
          sourceId: anchorVisibleId,
          targetId: anchorVisibleId,
          arcType: 'open',
          modelArcType: openArc.arcType,
          knots: [],
          openEndId: anchorVisibleId,
          openEndTreeNodeId: compositeId,
          terminal: true,
          freeEnd: {
            x: anchor.x + Math.cos(angle) * stubLen,
            y: anchor.y + Math.sin(angle) * stubLen,
          },
          referenceReversed: !(openArc.refToExternal ?? openArc.isSource),
        })
      }
      continue
    }
    for (const openArc of openArcList) {
      const externalLeafId = findLeafForModelNode(openArc.externalIri, tree)
      if (externalLeafId === null) {
        // §22 terminal: the external node lives in the referenced
        // artefact — dangle a stub off the composite, spread around
        // its top edge, draggable like any open-arc handle.
        const comp = nodeMap.get(compositeVisibleId)!
        const idx = openArcsOut.filter((a) => a.terminal && a.openEndId === compositeVisibleId).length
        const angle = -Math.PI / 2 + (idx - (openArcList.length - 1) / 2) * 0.55
        const stubLen = 80
        openArcsOut.push({
          modelArcIri: openArc.iri,
          sourceId: compositeVisibleId,
          targetId: compositeVisibleId,
          arcType: 'open',
          modelArcType: openArc.arcType,
          knots: [],
          openEndId: compositeVisibleId,
          openEndTreeNodeId: compositeId,
          terminal: true,
          freeEnd: {
            x: comp.x + Math.cos(angle) * stubLen,
            y: comp.y + Math.sin(angle) * stubLen,
          },
          referenceReversed: !(openArc.refToExternal ?? openArc.isSource),
        })
        continue
      }
      const externalVisibleId = findVisibleId(externalLeafId, viewNodeId, tree)
      if (externalVisibleId && nodeMap.has(externalVisibleId)) {
        // §15: the external node is the visible target iff isSource;
        // the reference direction points at it iff refToExternal.
        // Arrow lands at the source end when the two disagree.
        const refToExternal = openArc.refToExternal ?? openArc.isSource
        openArcsOut.push({
          modelArcIri: openArc.iri,
          sourceId: openArc.isSource ? compositeVisibleId : externalVisibleId,
          targetId: openArc.isSource ? externalVisibleId : compositeVisibleId,
          arcType: 'open',
          modelArcType: openArc.arcType,
          knots: knotStore.get(viewNodeId)?.get(openArc.iri) ?? [],
          openEndId: compositeVisibleId,
          openEndTreeNodeId: compositeId,
          referenceReversed: refToExternal !== openArc.isSource,
        })
      }
    }
  }

  return { treeNodeId: viewNodeId, nodes, arcs, openArcs: openArcsOut }
}

/** Find which leaf tree node owns a given model node IRI. */
function findLeafForModelNode(iri: string, tree: Tree): number | null {
  for (const [id, node] of tree.nodes) {
    if (node.children.length === 0 && node.iri === iri) {
      return id
    }
  }
  return null
}

/**
 * Find the visible ID for a leaf in a given view.
 * If the leaf is a child of the view node, return its tree node ID.
 * If the leaf is an ancestor, return `ancestor-{ancestorId}`.
 * If the leaf is a sibling, return `sibling-{siblingId}`.
 * If the leaf IS the view node, return `connector-{viewNodeId}`.
 * If the leaf is a descendant of a direct child, ancestor, or sibling,
 * return that visible ancestor's ID (arc projects to the composite).
 */
function findVisibleId(leafId: number, viewNodeId: number, tree: Tree): string | null {
  if (leafId === viewNodeId) return `connector-${viewNodeId}`

  const viewNode = tree.nodes.get(viewNodeId)
  if (!viewNode) return null

  // Is it a direct child?
  if (viewNode.children.includes(leafId)) return String(leafId)

  // Is it an ancestor?
  let current: number | null = viewNodeId
  while (current !== null) {
    const node = tree.nodes.get(current)
    if (!node) break
    if (node.parentId === leafId) return `ancestor-${leafId}`
    current = node.parentId ?? null
  }

  // Is it a sibling?
  if (viewNode.parentId !== null) {
    const parent = tree.nodes.get(viewNode.parentId)
    if (parent && parent.children.includes(leafId)) return `sibling-${leafId}`
  }

  // Is it a descendant of a direct child, ancestor, or sibling?
  // Walk up from the leaf to find the nearest ancestor visible in this view.
  let walk: number | null = leafId
  while (walk !== null) {
    const node = tree.nodes.get(walk)
    if (!node) break
    const parentId = node.parentId
    if (parentId === null) break

    // Check if parent is the view node (leaf is direct child — already handled above)
    if (parentId === viewNodeId) return String(walk)

    // Check if parent is an ancestor of the view node
    let anc: number | null = viewNodeId
    while (anc !== null) {
      const ancNode = tree.nodes.get(anc)
      if (!ancNode) break
      if (ancNode.parentId === parentId) return `ancestor-${parentId}`
      anc = ancNode.parentId ?? null
    }

    // Check if parent is a sibling of the view node
    if (viewNode.parentId !== null) {
      const viewParent = tree.nodes.get(viewNode.parentId)
      if (viewParent && viewParent.children.includes(parentId)) return `sibling-${parentId}`
    }

    walk = parentId
  }

  return null
}
