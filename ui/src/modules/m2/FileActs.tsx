import type { FileRow, FilesView } from '../../api/files'
import { getRemovalPreview, getResetPreview, removeFile, resetFiles } from '../../api/files'
import { ConfirmAct } from '../../kit/ConfirmAct'
import { REMOVE_CONFIRM, REMOVE_LABEL, START_OVER, START_OVER_CONFIRM, startOverTitle } from './words'

/**
 * Taking one file out: the way out of a check that blocks. The dialog lists
 * the backend's dry run — what goes with it, what it costs, and that nothing
 * is deleted — never this page's own idea of it.
 */
export function Remove({ row, view }: { row: FileRow; view: FilesView }) {
  const act = row.acts.remove
  return (
    <ConfirmAct
      studyId={view.id}
      act="remove_file"
      label={REMOVE_LABEL}
      dialogTitle={`Take ${row.name} out of the study`}
      confirmLabel={REMOVE_CONFIRM}
      disabled={!act.allowed}
      disabledReason={act.say ?? undefined}
      buttonProps={{ size: 'small', danger: true, 'data-testid': `remove-${row.name}` }}
      loadDryRun={async (signal) => {
        const said = await getRemovalPreview(view.id, row.name, signal)
        return {
          act: 'remove_file',
          strength: 'costly',
          // The dialog shows each line's `say`, so each one names its file:
          // what goes must be readable as a list of files, not of roles.
          deletes: [
            { what: said.file, say: `${said.file} — the data file` },
            ...said.companions.map((one) => ({
              what: one.name,
              say: `${one.name} — ${one.say}`,
            })),
          ],
          keeps: [{ what: 'The files themselves', say: said.kept_say }],
          approvals_lost: [],
          cost: said.invalidates_say ? { say: said.invalidates_say } : null,
          reason_required: false,
        }
      }}
      perform={() => removeFile(view.id, row.name, view.files_token)}
    />
  )
}

/**
 * Starting the files over: the one act of this page that destroys data
 * outright. The dialog lists the backend's dry run and the person types the
 * study's id, because unlike removing one file this keeps nothing back.
 */
export function StartOver({ view }: { view: FilesView }) {
  const act = view.acts.reset
  if (!view.files.length) return null
  return (
    <ConfirmAct
      studyId={view.id}
      act="reset_files"
      label={START_OVER}
      dialogTitle={startOverTitle(view.id)}
      confirmLabel={START_OVER_CONFIRM}
      disabled={!act.allowed}
      disabledReason={act.say ?? undefined}
      buttonProps={{ danger: true, 'data-testid': 'start-over' }}
      loadDryRun={async (signal) => {
        const said = await getResetPreview(view.id, signal)
        return {
          act: 'reset_files',
          // Nothing is kept back, so the person types the study's id.
          strength: 'irreversible',
          deletes: [
            ...said.data_files.map((name) => ({ what: name, say: `${name} — deleted` })),
            ...(said.sections_say
              ? [{ what: 'sections', say: said.sections_say }]
              : []),
            ...(said.derived.length
              ? [
                  {
                    what: 'derived',
                    say: `${said.derived.length} things made from the files — the dataset, the file check, the caches`,
                  },
                ]
              : []),
          ],
          keeps: [{ what: 'stated', say: said.kept_say }],
          approvals_lost: [],
          cost: { say: said.deleted_say },
          reason_required: false,
          type_to_confirm: said.type_to_confirm,
        }
      }}
      perform={(input) => resetFiles(view.id, input.typedId ?? '', view.files_token)}
    />
  )
}
