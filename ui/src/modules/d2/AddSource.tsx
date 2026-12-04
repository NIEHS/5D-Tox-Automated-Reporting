import { Alert, Button, Form, Input, Modal, Select, Space, Typography } from 'antd'
import { useState } from 'react'
import { addSource, type AddedSource, type SourceToAdd } from '../../api/demoWriting'
import { Refusal } from '../../kit/Refusal'
import { useStudyMutation } from '../../kit/useStudyState'

/**
 * Add a source by hand, so that text can cite it. The form asks for the parts
 * of the entry; whether the entry is complete is the backend's to say, and a
 * refusal is shown in its words. Nothing is listed or numbered here: a source
 * is listed in the references once printed text cites it.
 */

const KINDS: { value: string; label: string }[] = [
  { value: 'paper', label: 'Paper in a journal' },
  { value: 'book', label: 'Book' },
  { value: 'report', label: 'Report' },
  { value: 'website', label: 'Website' },
  { value: 'dataset', label: 'Dataset' },
  { value: 'software', label: 'Software' },
  { value: 'other', label: 'Other' },
]

export function AddSource({ studyId }: { studyId: string }) {
  const [open, setOpen] = useState(false)
  const [added, setAdded] = useState<AddedSource | null>(null)
  const [form] = Form.useForm<SourceToAdd>()
  const add = useStudyMutation(studyId, (values: SourceToAdd) => addSource(studyId, values), {
    onSuccess: (res) => {
      setAdded(res)
      setOpen(false)
      form.resetFields()
    },
  })
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }}>
      <Button data-testid="add-source" onClick={() => { add.reset(); setOpen(true) }}>
        Add a source by hand
      </Button>
      {added && (
        <Alert
          type={added.added ? 'success' : 'info'}
          showIcon
          closable
          onClose={() => setAdded(null)}
          data-testid="source-added"
          title={added.say}
          description={
            <Space orientation="vertical" size={2}>
              <Typography.Text>{added.entry}</Typography.Text>
              <span>
                Text cites it as{' '}
                <Typography.Text code copyable>
                  {added.token}
                </Typography.Text>
              </span>
            </Space>
          }
        />
      )}
      <Modal
        open={open}
        title="Add a source by hand"
        okText="Record the source"
        confirmLoading={add.isPending}
        onOk={() => form.submit()}
        onCancel={() => setOpen(false)}
        destroyOnHidden
      >
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Text type="secondary">
            The source is recorded with this study. It is listed in the references once printed text cites it, numbered at its first citation like every other source.
          </Typography.Text>
          {add.error && <Refusal error={add.error} studyId={studyId} title="The source was not recorded" />}
          <Form form={form} layout="vertical" initialValues={{ kind: 'paper' }} onFinish={(values) => add.mutate(values)}>
            <Form.Item name="kind" label="Kind of source" rules={[{ required: true }]}>
              <Select options={KINDS} aria-label="Kind of source" />
            </Form.Item>
            <Form.Item name="authors" label="Authors" extra="One to a line, as the entry prints them (Doe J).">
              <Input.TextArea autoSize={{ minRows: 2, maxRows: 6 }} />
            </Form.Item>
            <Form.Item name="title" label="Title">
              <Input />
            </Form.Item>
            <Form.Item name="container" label="Journal, book or publisher">
              <Input />
            </Form.Item>
            <Space wrap>
              <Form.Item name="year" label="Year">
                <Input style={{ width: 90 }} />
              </Form.Item>
              <Form.Item name="volume" label="Volume">
                <Input style={{ width: 90 }} />
              </Form.Item>
              <Form.Item name="issue" label="Issue">
                <Input style={{ width: 90 }} />
              </Form.Item>
              <Form.Item name="pages" label="Pages">
                <Input style={{ width: 120 }} />
              </Form.Item>
            </Space>
            <Form.Item name="doi" label="DOI">
              <Input placeholder="10.1000/xyz" />
            </Form.Item>
            <Form.Item name="url" label="Address">
              <Input placeholder="https://" />
            </Form.Item>
          </Form>
        </Space>
      </Modal>
    </Space>
  )
}
