// Keeps an error in one part of the page from taking the rest of it away.
import {Component, type ReactNode} from 'react'
import {client} from '../api/queries'

/** Draws its children again once there is a newer answer, or `at` is another address. Until then it shows what `instead` makes of the error. */
export class Guard extends Component<{at: string, instead?: (why: string) => ReactNode, children: ReactNode}, {failed: string | null}> {
  state = {failed: null as string | null}
  #stop = () => {}

  static getDerivedStateFromError = (err: unknown) => ({failed: err instanceof Error ? err.message : String(err)})

  componentDidMount() {
    this.#stop = client.getQueryCache().subscribe(e => { if (e.type === 'updated' && e.action.type === 'success') this.#again() })
  }
  componentDidUpdate(before: {at: string}) { if (before.at !== this.props.at) this.#again() }
  componentWillUnmount() { this.#stop() }
  #again() { if (this.state.failed !== null) this.setState({failed: null}) }

  render() {
    const {failed} = this.state
    return failed === null ? this.props.children : this.props.instead?.(failed) ?? null
  }
}
