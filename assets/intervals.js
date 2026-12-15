window.dash_clientside = window.dash_clientside || {};

window.dash_clientside.bonfire = {
    switchView(view) {
        return "dashboard view-" + view;
    },

    syncTimelines(heart, combined, session, selection, heartFigure, combinedFigure, viewport) {
        const skip = window.dash_clientside.no_update;
        const events = [heart, combined];
        const figures = [heartFigure, combinedFigure];
        if (!session || figures.some(figure => !figure)) {
            return [...figures.map(() => skip), skip];
        }

        const ids = ["heart-timeline", "gait-heart-timeline"];
        const trigger = window.dash_clientside.callback_context.triggered_id;
        const source = ids.indexOf(trigger);
        const padding = Math.max(session.end * 0.02, 0.5);
        const fullRange = [-padding, session.end + padding];
        const savedRange = viewport?.key === session.key ? viewport.range : fullRange;
        let range = savedRange;
        if (source !== -1) {
            const event = events[source];
            if (event?.["xaxis.autorange"] === true) {
                range = fullRange;
            } else if (Array.isArray(event?.["xaxis.range"])) {
                range = event["xaxis.range"];
            } else if (Number.isFinite(event?.["xaxis.range[0]"]) && Number.isFinite(event?.["xaxis.range[1]"])) {
                range = [event["xaxis.range[0]"], event["xaxis.range[1]"]];
            } else {
                return [...figures.map(() => skip), skip];
            }
        }

        const sameRange = (first, second) =>
            first?.length === 2 && second?.length === 2 &&
            Math.abs(first[0] - second[0]) < 1e-8 && Math.abs(first[1] - second[1]) < 1e-8;
        const selected = selection?.key === session.key ? selection.range : null;
        const highlight = selected ? [{
            type: "rect", xref: "x", yref: "paper",
            x0: selected[0], x1: selected[1], y0: 0, y1: 1,
            fillcolor: "rgba(9,105,88,0.12)", line: {width: 0}, layer: "below"
        }] : [];

        const updated = figures.map((figure, index) => {
            const layout = figure.layout;
            const hasHighlight = layout.shapes?.length > 0;
            const sameSelection = selected ?
                sameRange([layout.shapes?.[0]?.x0, layout.shapes?.[0]?.x1], selected) : !hasHighlight;
            if (sameSelection && sameRange(layout.xaxis?.range, range)) {
                return skip;
            }
            // The originating plot already applied a regular zoom. Avoid resetting its y-axis.
            if (source === index && sameSelection && !events[source]?.["xaxis.autorange"]) {
                return skip;
            }
            return {
                ...figure,
                layout: {...layout, xaxis: {...layout.xaxis, range, autorange: false}, shapes: highlight}
            };
        });
        const newViewport = viewport?.key === session.key && sameRange(viewport.range, range) ?
            skip : {key: session.key, range};
        return [...updated, newViewport];
    },

    selectInterval(apply, useView, reset, gaitClick, session, start, end, viewport, selection) {
        const skip = window.dash_clientside.no_update;
        if (!session) {
            return [skip, skip, skip, skip, skip];
        }

        const context = window.dash_clientside.callback_context;
        const trigger = context.triggered_id;
        if (!trigger || context.triggered.some(event => event.prop_id === "interval-data.data")) {
            if (selection?.key === session.key) {
                const [from, to] = selection.range || [0, session.end];
                return [skip, from, to, "", selection.note || ""];
            }
            return [{key: session.key, range: null}, 0, session.end, "", ""];
        }
        if (trigger === "interval-reset" && reset) {
            return [{key: session.key, range: null}, 0, session.end, "", ""];
        }
        if (trigger === "gait-heart-timeline") {
            const point = gaitClick?.points?.[0];
            if (!point) {
                return [skip, skip, skip, skip, skip];
            }
            const window = session.bout_windows.find(row => row[0] === point.x && row[3] === point.y);
            if (!window) {
                return [skip, skip, skip, skip, "An assigned gait and valid stride interval are needed to select a bout."];
            }
            const [, from, to, gait, assigned] = window;
            const kind = assigned >= session.minimum_bout_seconds ? "bout" : "short segment";
            const show = value => String(Number(value.toFixed(3)));
            const note = `${gait} ${kind} · ${show(from)}–${show(to)} s · ${show(assigned)} s assigned`;
            return [{key: session.key, range: [from, to], note}, from, to, "", note];
        }
        if (trigger === "interval-use-view" && useView) {
            const visible = viewport?.key === session.key ? viewport.range : [0, session.end];
            start = Math.max(0, visible[0]);
            end = Math.min(session.end, visible[1]);
        } else if (trigger !== "interval-apply" || !apply) {
            return [skip, skip, skip, skip, skip];
        }
        if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end > session.end || start >= end) {
            return [skip, skip, skip, "Enter a start and end within the session, with the end later than the start.", skip];
        }
        return [{key: session.key, range: [start, end]}, start, end, "", ""];
    },
};
